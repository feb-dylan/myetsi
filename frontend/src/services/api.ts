/**
 * Backend API client.
 *
 * In development VITE_API_BASE_URL is empty and Vite proxies /api to FastAPI.
 * In production it points at the deployed backend.
 */
const BASE_URL = String(import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')

export const UPLOAD_ERROR_CODES = [
  // From the backend (app/schemas/speech.py ErrorDetail.code)
  'unsupported_type',
  'content_mismatch',
  'too_large',
  'empty',
  // Client-side
  'network',
  'timeout',
  'server',
] as const

export type ApiErrorCode = (typeof UPLOAD_ERROR_CODES)[number]

export class ApiError extends Error {
  readonly code: ApiErrorCode

  constructor(code: ApiErrorCode, message?: string) {
    super(message ?? code)
    this.name = 'ApiError'
    this.code = code
  }
}

export interface UploadResult {
  status: 'received'
  format: 'webm' | 'ogg' | 'mp4' | 'wav'
  content_type: string
  size_bytes: number
}

function isKnownCode(value: unknown): value is ApiErrorCode {
  return typeof value === 'string' && (UPLOAD_ERROR_CODES as readonly string[]).includes(value)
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

/** Sends the recording as the raw request body (decided: no multipart, never spooled to disk). */
export async function uploadAudio(
  blob: Blob,
  { timeoutMs = 30_000 }: { timeoutMs?: number } = {},
): Promise<UploadResult> {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), timeoutMs)

  let response: Response
  try {
    response = await fetch(`${BASE_URL}/api/speech/upload`, {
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
  return (await response.json()) as UploadResult
}
