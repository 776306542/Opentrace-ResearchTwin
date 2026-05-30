/** Communicate with the local FastAPI backend */

import { API_BASE } from './config'
import type { PagePayload } from './types'

export { API_BASE } from './config'

const CHUNK_SIZE = 30000

const LARGE_FIELDS = ['raw_text', 'markdown', 'html_excerpt'] as const
type LargeField = (typeof LARGE_FIELDS)[number]

export class ApiError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    })
    if (!res.ok) {
      const detail = await res.text()
      throw new ApiError(`HTTP ${res.status}: ${detail}`)
    }
    return (await res.json()) as T
  } catch (err) {
    if (err instanceof ApiError) throw err
    throw new ApiError(`Cannot reach backend — ensure OpenTrace Server is running (${API_BASE})`)
  }
}

export async function checkHealth(): Promise<boolean> {
  try {
    await request<{ status: string }>('/api/health')
    return true
  } catch {
    return false
  }
}

export async function startSession(): Promise<{
  session_id: string
  status: string
  started_at: string
}> {
  return request('/api/session/start', { method: 'POST' })
}

export async function endSession(sessionId: string): Promise<{
  session_id: string
  summary: string
  obsidian_file_path: string
  page_count: number
}> {
  return request(`/api/session/end/${sessionId}`, { method: 'POST' })
}

export async function getSession(sessionId: string): Promise<{ page_count: number }> {
  return request(`/api/session/${sessionId}`)
}

function splitField(value: string): string[] {
  if (!value || value.length <= CHUNK_SIZE) return value ? [value] : ['']
  const chunks: string[] = []
  for (let i = 0; i < value.length; i += CHUNK_SIZE) {
    chunks.push(value.slice(i, i + CHUNK_SIZE))
  }
  return chunks
}

function needsChunkedUpload(page: PagePayload): boolean {
  return LARGE_FIELDS.some((field) => page[field].length > CHUNK_SIZE)
}

type CaptureResult = { page_id: number; obsidian_file_path: string; is_duplicate: boolean; pending?: boolean }

/** Upload large page fields in chunks to avoid truncation */
export async function capturePage(sessionId: string, page: PagePayload): Promise<CaptureResult> {
  if (!needsChunkedUpload(page)) {
    return request('/api/capture/page', {
      method: 'POST',
      body: JSON.stringify({ session_id: sessionId, page }),
    })
  }

  const captureToken = crypto.randomUUID()
  const fieldChunks: Record<LargeField, string[]> = {
    raw_text: splitField(page.raw_text),
    markdown: splitField(page.markdown),
    html_excerpt: splitField(page.html_excerpt),
  }
  const chunkManifest: Record<LargeField, number> = {
    raw_text: fieldChunks.raw_text.length,
    markdown: fieldChunks.markdown.length,
    html_excerpt: fieldChunks.html_excerpt.length,
  }
  const maxRounds = Math.max(...Object.values(chunkManifest))

  let lastResponse: CaptureResult | null = null

  for (let round = 0; round < maxRounds; round++) {
    const isFinal = round === maxRounds - 1

    if (round === 0) {
      lastResponse = await request<CaptureResult>('/api/capture/page', {
        method: 'POST',
        body: JSON.stringify({
          session_id: sessionId,
          capture_token: captureToken,
          chunk_manifest: chunkManifest,
          finalize: isFinal,
          page: {
            ...page,
            raw_text: fieldChunks.raw_text[0] ?? '',
            markdown: fieldChunks.markdown[0] ?? '',
            html_excerpt: fieldChunks.html_excerpt[0] ?? '',
          },
        }),
      })
    } else {
      const chunksThisRound = LARGE_FIELDS.flatMap((field) => {
        const data = fieldChunks[field][round]
        if (data === undefined) return []
        return [{ field, field_chunk_index: round, data }]
      })

      lastResponse = await request<CaptureResult>('/api/capture/page', {
        method: 'POST',
        body: JSON.stringify({
          session_id: sessionId,
          capture_token: captureToken,
          finalize: isFinal,
          page: {
            title: page.title,
            url: page.url,
            hostname: page.hostname,
            canonical: page.canonical,
            meta_description: page.meta_description,
            captured_at: page.captured_at,
            scroll_depth: page.scroll_depth,
            raw_text: '',
            html_excerpt: '',
            markdown: '',
            headings: [],
            paragraphs: [],
            tables: [],
            code_blocks: [],
            images: [],
            links: [],
          },
          field_chunks: chunksThisRound,
        }),
      })
    }

    if (lastResponse.is_duplicate) return lastResponse
    if (lastResponse.pending) continue
    if (isFinal && lastResponse.page_id) return lastResponse
  }

  return lastResponse!
}
