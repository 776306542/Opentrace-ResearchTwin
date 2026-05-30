/**
 * Content Script — extract research material from the current page.
 * Does not read cookies, localStorage, password fields, or form inputs.
 */

import type { PagePayload } from '../shared/types'
import { enhancedExtractPage } from './enhanced-extract'

// Respond to background capture requests (async extract with wait + scroll)
chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.action === 'EXTRACT_PAGE') {
    enhancedExtractPage()
      .then((page: PagePayload) => {
        sendResponse({ success: true, page })
      })
      .catch((err: unknown) => {
        sendResponse({
          success: false,
          error: err instanceof Error ? err.message : 'Failed to extract page',
        })
      })
    return true
  }
  return false
})
