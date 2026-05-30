/**
 * Background Service Worker — global capture state and auto-capture logic.
 */

import { capturePage, endSession, getSession, startSession } from '../shared/api'
import {
  DEFAULT_STATE,
  type AppState,
  type MessageRequest,
  type MessageResponse,
  type PagePayload,
} from '../shared/types'

const STORAGE_KEY = 'opentrace_state'

/** Internal page URL prefixes that cannot be captured */
const SKIP_URL_PREFIXES = ['chrome://', 'chrome-extension://', 'edge://', 'about:']

async function loadState(): Promise<AppState> {
  const result = await chrome.storage.local.get(STORAGE_KEY)
  return (result[STORAGE_KEY] as AppState) ?? { ...DEFAULT_STATE }
}

async function saveState(state: AppState): Promise<void> {
  await chrome.storage.local.set({ [STORAGE_KEY]: state })
}

async function updateState(partial: Partial<AppState>): Promise<AppState> {
  const state = { ...(await loadState()), ...partial }
  await saveState(state)
  return state
}

function isCapturableUrl(url: string | undefined): boolean {
  if (!url) return false
  return !SKIP_URL_PREFIXES.some((prefix) => url.startsWith(prefix))
}

/** Request page content from the content script */
async function extractFromTab(tabId: number): Promise<PagePayload | null> {
  try {
    const response = await chrome.tabs.sendMessage(tabId, { action: 'EXTRACT_PAGE' })
    if (response?.success && response.page) {
      return response.page as PagePayload
    }
    return null
  } catch {
    // Content script may not be injected yet (e.g. chrome:// pages)
    return null
  }
}

/** Capture a tab and report to the backend */
async function captureTab(tabId: number, url: string): Promise<void> {
  const state = await loadState()
  if (!state.sessionId || state.status !== 'recording') return
  if (!isCapturableUrl(url)) return

  // Client-side dedup: same session + URL
  if (state.capturedUrls.includes(url)) return

  const page = await extractFromTab(tabId)
  if (!page) return

  try {
    const result = await capturePage(state.sessionId, page)
    if (!result.is_duplicate) {
      await updateState({
        capturedUrls: [...state.capturedUrls, url],
        pageCount: state.pageCount + 1,
        lastError: null,
      })
    } else {
      // Backend also marked duplicate — sync URL list
      if (!state.capturedUrls.includes(url)) {
        await updateState({
          capturedUrls: [...state.capturedUrls, url],
          lastError: null,
        })
      }
    }
  } catch (err) {
    await updateState({
      lastError: err instanceof Error ? err.message : 'Capture failed',
    })
  }
}

/** Manually save the active tab */
async function saveCurrentPage(): Promise<MessageResponse> {
  const state = await loadState()
  if (!state.sessionId) {
    return { success: false, error: 'Start a research session first' }
  }

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true })
  if (!tab?.id || !tab.url || !isCapturableUrl(tab.url)) {
    return { success: false, error: 'This page cannot be captured' }
  }

  const page = await extractFromTab(tab.id)
  if (!page) {
    return { success: false, error: 'Could not extract page content' }
  }

  try {
    const result = await capturePage(state.sessionId, page)
    let newState = await loadState()
    if (!result.is_duplicate && !newState.capturedUrls.includes(tab.url)) {
      newState = await updateState({
        capturedUrls: [...newState.capturedUrls, tab.url],
        pageCount: newState.pageCount + 1,
        lastError: null,
      })
    } else if (!newState.capturedUrls.includes(tab.url)) {
      newState = await updateState({
        capturedUrls: [...newState.capturedUrls, tab.url],
        lastError: null,
      })
    } else {
      newState = await updateState({ lastError: null })
    }
    return { success: true, state: newState }
  } catch (err) {
    const error = err instanceof Error ? err.message : 'Save failed'
    const newState = await updateState({ lastError: error })
    return { success: false, error, state: newState }
  }
}

async function handleStart(): Promise<MessageResponse> {
  const current = await loadState()
  // Resume from paused — keep current session
  if (current.status === 'paused' && current.sessionId) {
    const newState = await updateState({ status: 'recording', lastError: null })
    return { success: true, state: newState }
  }

  try {
    const session = await startSession()
    const state = await updateState({
      status: 'recording',
      sessionId: session.session_id,
      pageCount: 0,
      capturedUrls: [],
      lastError: null,
    })
    return { success: true, state }
  } catch (err) {
    const error = err instanceof Error ? err.message : 'Failed to start'
    const state = await updateState({ lastError: error })
    return { success: false, error, state }
  }
}

async function handlePause(): Promise<MessageResponse> {
  const state = await loadState()
  if (state.status !== 'recording') {
    return { success: false, error: 'Not currently recording', state }
  }
  const newState = await updateState({ status: 'paused', lastError: null })
  return { success: true, state: newState }
}

async function handleEnd(): Promise<MessageResponse> {
  const state = await loadState()
  if (!state.sessionId) {
    return { success: false, error: 'No active session', state }
  }

  try {
    await endSession(state.sessionId)
    const newState = await updateState({
      ...DEFAULT_STATE,
      lastError: null,
    })
    return { success: true, state: newState }
  } catch (err) {
    const error = err instanceof Error ? err.message : 'Failed to end session'
    const newState = await updateState({ lastError: error })
    return { success: false, error, state: newState }
  }
}

async function handleGetState(): Promise<MessageResponse> {
  let state = await loadState()
  // Sync page count from backend
  if (state.sessionId) {
    try {
      const detail = await getSession(state.sessionId)
      state = await updateState({ pageCount: detail.page_count, lastError: null })
    } catch (err) {
      state = await updateState({
        lastError: err instanceof Error ? err.message : 'Could not sync state',
      })
    }
  }
  return { success: true, state }
}

// Popup message routing
chrome.runtime.onMessage.addListener((message: MessageRequest, _sender, sendResponse) => {
  const handlers: Record<string, () => Promise<MessageResponse>> = {
    GET_STATE: handleGetState,
    START_RESEARCH: handleStart,
    PAUSE_RESEARCH: handlePause,
    END_RESEARCH: handleEnd,
    SAVE_CURRENT_PAGE: saveCurrentPage,
  }

  const handler = handlers[message.action]
  if (handler) {
    handler().then(sendResponse)
    return true
  }
  return false
})

// On navigation complete while recording
chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.status !== 'complete') return
  if (!tab.url) return

  loadState().then((state) => {
    if (state.status === 'recording') {
      captureTab(tabId, tab.url!)
    }
  })
})

// Initialize storage on first install (do not overwrite existing session)
chrome.runtime.onInstalled.addListener(async (details) => {
  if (details.reason === 'install') {
    await saveState({ ...DEFAULT_STATE })
  }
})
