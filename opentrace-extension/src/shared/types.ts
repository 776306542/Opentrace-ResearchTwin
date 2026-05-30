/** Capture state and message types */

export type RecordingStatus = 'idle' | 'recording' | 'paused'

export interface ImageInfo {
  alt: string
  src: string
}

export interface PagePayload {
  title: string
  url: string
  hostname: string
  canonical: string
  meta_description: string
  captured_at: string
  raw_text: string
  html_excerpt: string
  markdown: string
  headings: string[]
  paragraphs: string[]
  tables: string[]
  code_blocks: string[]
  images: ImageInfo[]
  links: string[]
  scroll_depth: number
}

export interface AppState {
  status: RecordingStatus
  sessionId: string | null
  pageCount: number
  capturedUrls: string[]
  lastError: string | null
}

export const DEFAULT_STATE: AppState = {
  status: 'idle',
  sessionId: null,
  pageCount: 0,
  capturedUrls: [],
  lastError: null,
}

/** Popup ↔ Background messages */
export type MessageAction =
  | 'GET_STATE'
  | 'START_RESEARCH'
  | 'PAUSE_RESEARCH'
  | 'END_RESEARCH'
  | 'SAVE_CURRENT_PAGE'
  | 'STATE_UPDATED'

export interface MessageRequest {
  action: MessageAction
}

export interface MessageResponse {
  success: boolean
  state?: AppState
  error?: string
}
