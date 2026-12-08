/**
 * Backend API client.
 *
 * In development VITE_API_BASE_URL is empty and Vite proxies /api to FastAPI.
 * In production it points at the deployed backend.
 */
const BASE_URL = String(import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')

export const API_ERROR_CODES = [
  // From the backend (app/schemas/errors.py ErrorCode)
  'invalid_request',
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
  'empty_question',
  'question_too_long',
  'unsupported_grade',
  'unsupported_subject',
  'rate_limited',
  'llm_rate_limited',
  'llm_unavailable',
  'llm_timeout',
  'llm_bad_response',
  'llm_failed',
  // Student accounts (Phase 7)
  'invalid_username',
  'username_taken',
  'password_too_short',
  'password_too_long',
  'password_too_common',
  'password_same_as_username',
  'invalid_display_name',
  'invalid_credentials',
  'not_authenticated',
  'forbidden_origin',
  'accounts_unavailable',
  'wrong_password',
  'conversation_not_found',
  // Library (summaries and quizzes)
  'library_unavailable',
  'forbidden',
  'book_not_found',
  'question_not_found',
  'already_added',
  'zawgyi',
  'bad_encoding',
  'no_text',
  'bad_pdf',
  'title_required',
  'bad_document',
  // OCR / Computer vision
  'ocr_unavailable',
  'bad_image',
  'ocr_failed',
  // Braille
  'braille_unavailable',
  // Study progress
  'progress_unavailable',
  // TTS
  'tts_unavailable',
  'synthesis_failed',
  'text_too_long',
  'nothing_to_say',
  // Client-side
  'network',
  'timeout',
  'aborted',
  'server',
] as const

export type ApiErrorCode = (typeof API_ERROR_CODES)[number]

export class ApiError extends Error {
  readonly code: ApiErrorCode
  /** From the Retry-After header on 429 responses. */
  readonly retryAfterSeconds?: number

  constructor(code: ApiErrorCode, message?: string, retryAfterSeconds?: number) {
    super(message ?? code)
    this.name = 'ApiError'
    this.code = code
    this.retryAfterSeconds = retryAfterSeconds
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

function readRetryAfter(response: Response): number | undefined {
  const seconds = Number(response.headers.get('Retry-After'))
  return Number.isFinite(seconds) && seconds > 0 ? Math.ceil(seconds) : undefined
}

interface PostOptions {
  timeoutMs: number
  /** Cancels the request; it then rejects with code 'aborted'. */
  signal?: AbortSignal
}

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE'

/** POST with a timeout and optional cancellation. Errors become ApiError with a stable code. */
function post<T>(
  path: string,
  body: BodyInit,
  contentType: string,
  options: PostOptions,
): Promise<T> {
  return send<T>('POST', path, body, contentType, options)
}

/**
 * JSON request for the account and history APIs (Phase 7). The login cookie travels with
 * it automatically. Resolves undefined for 204 No Content.
 */
export function request<T>(
  method: Method,
  path: string,
  {
    body,
    timeoutMs = 30_000,
    signal,
  }: { body?: unknown; timeoutMs?: number; signal?: AbortSignal } = {},
): Promise<T> {
  return body === undefined
    ? send<T>(method, path, undefined, undefined, { timeoutMs, signal })
    : send<T>(method, path, JSON.stringify(body), 'application/json', { timeoutMs, signal })
}

async function send<T>(
  method: Method,
  path: string,
  body: BodyInit | undefined,
  contentType: string | undefined,
  { timeoutMs, signal, headers = {} }: PostOptions & { headers?: Record<string, string> },
): Promise<T> {
  if (signal?.aborted) throw new ApiError('aborted')
  const controller = new AbortController()
  let timedOut = false
  const timer = window.setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)
  const onAbort = () => controller.abort()
  signal?.addEventListener('abort', onAbort)

  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      headers: contentType ? { ...headers, 'Content-Type': contentType } : headers,
      body,
      // Sends the httpOnly login cookie (also when the API is on its own subdomain, Phase 9).
      credentials: 'include',
      signal: controller.signal,
    })
  } catch {
    if (timedOut) throw new ApiError('timeout')
    throw new ApiError(controller.signal.aborted ? 'aborted' : 'network')
  } finally {
    window.clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
  }

  if (!response.ok) {
    throw new ApiError(await readErrorCode(response), undefined, readRetryAfter(response))
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

/** POST a recording as the raw request body (decided: no multipart, never spooled to disk). */
function postAudio<T>(path: string, blob: Blob, timeoutMs: number): Promise<T> {
  return post<T>(path, blob, blob.type || 'application/octet-stream', { timeoutMs })
}

/**
 * Burmese speech -> text. CPU inference plus a possible cold start on free hosting can
 * take a while, so the timeout is generous.
 */
export function transcribeAudio(
  blob: Blob,
  { timeoutMs = 90_000, language = 'my' }: { timeoutMs?: number; language?: 'my' | 'en' } = {},
): Promise<TranscriptionResult> {
  const query = language === 'en' ? '?language=en' : ''
  return postAudio<TranscriptionResult>(`/api/speech/transcribe${query}`, blob, timeoutMs)
}

/** One short piece of text -> WAV, in the Burmese (MyanmarTTS) or English (Piper) voice. */
export async function synthesizeSpeech(
  text: string,
  language: 'my' | 'en',
  { timeoutMs = 60_000, signal }: { timeoutMs?: number; signal?: AbortSignal } = {},
): Promise<Blob> {
  if (signal?.aborted) throw new ApiError('aborted')
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), timeoutMs)
  const onAbort = () => controller.abort()
  signal?.addEventListener('abort', onAbort)
  let response: Response
  try {
    response = await fetch(`${BASE_URL}/api/speech/synthesize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, language }),
      credentials: 'include',
      signal: controller.signal,
    })
  } catch {
    throw new ApiError(signal?.aborted ? 'aborted' : 'network')
  } finally {
    window.clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
  }
  if (!response.ok) {
    throw new ApiError(await readErrorCode(response), undefined, readRetryAfter(response))
  }
  return response.blob()
}

export interface OcrResult {
  text: string
  language: 'my' | 'en'
  processing_ms: number
  engine: string
}

/** Extract Burmese/English text from a page image (raw request body, in memory on server). */
export function extractImageText(
  file: File | Blob,
  {
    language = 'auto',
    timeoutMs = 60_000,
  }: { language?: 'auto' | 'my' | 'en'; timeoutMs?: number } = {},
): Promise<OcrResult> {
  const query = language === 'auto' ? '' : `?language=${language}`
  return send<OcrResult>(
    'POST',
    `/api/ocr/extract${query}`,
    file,
    file.type || 'application/octet-stream',
    {
      timeoutMs,
    },
  )
}

/** Upload a file as the raw request body (library books). */
export function postFile<T>(path: string, file: File, timeoutMs = 300_000): Promise<T> {
  return send<T>('POST', path, file, file.type || 'application/octet-stream', {
    timeoutMs,
    headers: { 'X-File-Name': encodeURIComponent(file.name) },
  })
}

// --- AI tutor ---------------------------------------------------------------------------

/** Language of questions and answers: Burmese or English. */
export type AnswerLanguage = 'my' | 'en'
export const ANSWER_LANGUAGES: readonly AnswerLanguage[] = ['my', 'en']

/** "book": answers from the subject's textbook; "free": general-knowledge questions. */
export type StudyMode = 'book' | 'free'
export const STUDY_MODES: readonly StudyMode[] = ['book', 'free']

export const SUBJECT_IDS = [
  'myanmar',
  'english',
  'mathematics',
  'physics',
  'chemistry',
  'biology',
] as const

export type SubjectId = (typeof SUBJECT_IDS)[number]

export const VISIBLE_SUBJECT_IDS: readonly SubjectId[] = SUBJECT_IDS

/** Grades the tutor supports (backend app/core/curriculum.py). Grade 12 only for now. */
export const SUPPORTED_GRADES = [12] as const

export type Grade = (typeof SUPPORTED_GRADES)[number]

export interface HistoryMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface AskRequest {
  question: string
  grade: Grade
  subject: SubjectId
  conversation_id?: string
  /** Earlier turns, oldest first. The backend keeps only the most recent ones. */
  history: HistoryMessage[]
}

export interface AskResponse {
  /** Burmese answer, plain text (no Markdown). */
  answer: string
  status: 'completed'
  conversation_id: string | null
  /** True only when textbook passages were used (Phase 6). */
  grounded: boolean
  sources: { textbook: string; chapter: string | null; page: number | null }[]
  /** The answer was cut short at the length limit. */
  truncated: boolean
  model: string
  latency_ms: number
  prompt_version: string
}

/**
 * Ask the AI tutor. Free hosted models can take 20+ seconds (plus a cold start on free
 * hosting), so the timeout is generous.
 */
export async function askTutor(
  request: AskRequest,
  { timeoutMs = 90_000, signal }: { timeoutMs?: number; signal?: AbortSignal } = {},
): Promise<AskResponse> {
  const result = await post<AskResponse>(
    '/api/ai/ask',
    JSON.stringify(request),
    'application/json',
    { timeoutMs, signal },
  )
  // Never show or speak "undefined" if a proxy or an old backend answers something else.
  if (typeof result?.answer !== 'string' || !result.answer.trim()) throw new ApiError('server')
  return result
}
