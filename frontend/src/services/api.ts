/**
 * Backend API client.
 *
 * In development VITE_API_BASE_URL is empty and Vite proxies /api to FastAPI.
 * In production it points at the deployed backend.
 */
const BASE_URL = String(import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')

export const API_ERROR_CODES = [
  // From the backend (app/schemas/speech.py ErrorCode)
  'unsupported_type',
  'content_mismatch',
  'too_large',
  'empty',
  'decode_failed',
  'too_long',
  'too_short',
  'no_speech',
  'asr_unavailable',
  'transcription_failed',
  // Client-side
  'network',
  'timeout',
  'server',
] as const

export type ApiErrorCode = (typeof API_ERROR_CODES)[number]

export class ApiError extends Error {
  readonly code: ApiErrorCode

  constructor(code: ApiErrorCode, message?: string) {
    super(message ?? code)
    this.name = 'ApiError'
    this.code = code
  }
}

export interface TranscriptionResult {
  /** Recognized Burmese text (Myanmar Unicode). */
  text: string
  syllables: string[]
  language: 'my'
  status: 'completed'
  duration_seconds: number
  processing_ms: number
  engine: string
}

function isKnownCode(value: unknown): value is ApiErrorCode {
  return typeof value === 'string' && (API_ERROR_CODES as readonly string[]).includes(value)
}

async function readErrorCode(response: Response): Promise<ApiErrorCode> {
  try {
    const body: unknown = await response.json()
    const code = (body as { detail?: { code?: unknown } })?.detail?.code
    if (isKnownCode(code)) return code
  } catch {
    // Not JSON (e.g. proxy error page).
  }
  return 'server'
}

/** POST a recording as the raw request body (decided: no multipart, never spooled to disk). */
async function postAudio<T>(path: string, blob: Blob, timeoutMs: number): Promise<T> {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), timeoutMs)

  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': blob.type || 'application/octet-stream' },
      body: blob,
      signal: controller.signal,
    })
  } catch {
    throw new ApiError(controller.signal.aborted ? 'timeout' : 'network')
  } finally {
    window.clearTimeout(timer)
  }

  if (!response.ok) throw new ApiError(await readErrorCode(response))
  return (await response.json()) as T
}

/**
 * Burmese speech -> text. CPU inference plus a possible cold start on free hosting can
 * take a while, so the timeout is generous.
 */
export function transcribeAudio(
  blob: Blob,
  { timeoutMs = 90_000 }: { timeoutMs?: number } = {},
): Promise<TranscriptionResult> {
  return postAudio<TranscriptionResult>('/api/speech/transcribe', blob, timeoutMs)
}
