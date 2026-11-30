/**
 * WebSocket client for the learning session (backend app/api/session.py documents the
 * protocol). One connection carries the whole voice loop: recording -> transcript ->
 * answer -> spoken answer, pushed sentence by sentence.
 *
 * Reconnects automatically with back-off. After reconnecting it sends `start` again with
 * the conversation history kept in the browser, so the conversation continues.
 */
import type { AnswerLanguage, Grade, HistoryMessage, StudyMode, SubjectId } from './api'

export const SESSION_PATH = '/ws/learning-session'

export interface TextbookSource {
  textbook: string
  chapter: string | null
  page: number | null
}
/** Back-off between reconnect attempts (the last value repeats). */
export const RECONNECT_DELAYS_MS = [1000, 2000, 4000, 8000, 15000]
/** Keeps proxies and free hosting from closing an idle connection. */
export const PING_INTERVAL_MS = 25_000

export type Stage = 'transcribing' | 'thinking' | 'speaking'

export type ServerMessage =
  | {
      type: 'ready'
      session_id: string
      asr: boolean
      tts: boolean
      /** English speech recognition (Whisper) and English voice (Piper) are available. */
      asr_en?: boolean
      tts_en?: boolean
      tutor: boolean
      /** Phase 7: the login cookie was recognised. */
      signed_in?: boolean
      /** Phase 7: questions and answers are being saved to the account. */
      saving?: boolean
      /** Phase 7: the saved conversation being continued (null = none). */
      conversation_id?: string | null
    }
  | { type: 'saved'; turn: number; conversation_id: string }
  | { type: 'status'; turn: number; stage: Stage }
  | { type: 'transcript'; turn: number; text: string }
  | {
      type: 'answer'
      turn: number
      answer: string
      truncated: boolean
      grounded: boolean
      /** Textbook passages the answer used (from the database). */
      sources?: TextbookSource[]
      segments: number
      language?: AnswerLanguage
      mode?: StudyMode
    }
  | { type: 'audio'; turn: number; index: number; total: number; duration: number }
  | { type: 'audio_error'; turn: number; index: number; code: string }
  | { type: 'done'; turn: number }
  | { type: 'cancelled'; turn: number }
  | { type: 'error'; turn: number | null; code: string; stage?: Stage; retry_after?: number }
  | { type: 'reset' }
  | { type: 'subject'; subject: SubjectId }
  | { type: 'speak'; speak: boolean }
  | { type: 'language'; language: AnswerLanguage }
  | { type: 'mode'; mode: StudyMode }
  | { type: 'pong' }

export interface StartPayload {
  grade: Grade
  subject: SubjectId
  /** false = text answers only (no speech synthesis on the server). */
  speak: boolean
  /** Language of questions and answers ("my" Burmese, "en" English). */
  language: AnswerLanguage
  /** "book": answers from the textbook; "free": general knowledge. */
  mode: StudyMode
  history: HistoryMessage[]
  /** Signed-in students: keep adding to this saved conversation. */
  conversation_id?: string
}

export interface SessionHandlers {
  /** A server message. For `audio`, `audio` is the WAV payload that followed it. */
  onMessage: (message: ServerMessage, audio?: Blob) => void
  /** The connection dropped; `attempt` counts reconnect attempts since the last success. */
  onDisconnect?: (attempt: number) => void
}

type SocketFactory = (url: string) => WebSocket

export function sessionUrl(): string {
  const base = String(import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')
  if (base) return base.replace(/^http/, 'ws') + SESSION_PATH
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}${SESSION_PATH}`
}

export class LearningSessionClient {
  private socket: WebSocket | null = null
  private attempt = 0
  private reconnectTimer: number | undefined
  private pingTimer: number | undefined
  private pendingAudio: Extract<ServerMessage, { type: 'audio' }> | null = null
  private stopped = false
  private readonly handlers: SessionHandlers
  private readonly startPayload: () => StartPayload
  private readonly createSocket: SocketFactory
  private readonly url: string

  constructor(
    handlers: SessionHandlers,
    /** Read on every (re)connect, so it always has the latest subject and history. */
    startPayload: () => StartPayload,
    createSocket: SocketFactory = (url) => new WebSocket(url),
    url: string = sessionUrl(),
  ) {
    this.handlers = handlers
    this.startPayload = startPayload
    this.createSocket = createSocket
    this.url = url
  }

  get isOpen(): boolean {
    return this.socket?.readyState === WebSocket.OPEN
  }

  connect(): void {
    this.stopped = false
    window.clearTimeout(this.reconnectTimer)
    let socket: WebSocket
    try {
      socket = this.createSocket(this.url)
    } catch {
      this.scheduleReconnect()
      return
    }
    socket.binaryType = 'blob'
    this.socket = socket

    socket.onopen = () => {
      socket.send(JSON.stringify({ type: 'start', ...this.startPayload() }))
      window.clearInterval(this.pingTimer)
      this.pingTimer = window.setInterval(() => this.send({ type: 'ping' }), PING_INTERVAL_MS)
    }
    socket.onmessage = (event: MessageEvent) => this.onMessage(event.data)
    socket.onclose = () => {
      if (this.socket !== socket) return
      this.socket = null
      this.pendingAudio = null
      window.clearInterval(this.pingTimer)
      if (this.stopped) return
      this.handlers.onDisconnect?.(this.attempt + 1)
      this.scheduleReconnect()
    }
    // onerror is always followed by onclose, which handles reconnection.
  }

  private scheduleReconnect(): void {
    if (this.stopped) return
    const delay = RECONNECT_DELAYS_MS[Math.min(this.attempt, RECONNECT_DELAYS_MS.length - 1)]
    this.attempt += 1
    this.reconnectTimer = window.setTimeout(() => this.connect(), delay)
  }

  private onMessage(data: unknown): void {
    if (typeof data !== 'string') {
      // Binary frame: the WAV announced by the preceding `audio` message.
      const meta = this.pendingAudio
      this.pendingAudio = null
      if (meta && data instanceof Blob) {
        this.handlers.onMessage(meta, new Blob([data], { type: 'audio/wav' }))
      }
      return
    }
    let message: ServerMessage
    try {
      message = JSON.parse(data) as ServerMessage
    } catch {
      return
    }
    if (message.type === 'audio') {
      this.pendingAudio = message
      return
    }
    if (message.type === 'ready') this.attempt = 0
    this.handlers.onMessage(message)
  }

  /** Returns false when not connected (the caller tells the student). */
  send(message: Record<string, unknown>): boolean {
    if (!this.isOpen || !this.socket) return false
    this.socket.send(JSON.stringify(message))
    return true
  }

  sendAudio(turn: number, blob: Blob): boolean {
    if (!this.send({ type: 'ask_audio', mime: blob.type || 'audio/webm', turn })) return false
    this.socket?.send(blob)
    return true
  }

  /** Reconnect now (e.g. the student pressed "Try again"), skipping the back-off wait. */
  reconnectNow(): void {
    if (this.isOpen) return
    this.attempt = 0
    this.socket?.close()
    this.socket = null
    this.connect()
  }

  close(): void {
    this.stopped = true
    window.clearTimeout(this.reconnectTimer)
    window.clearInterval(this.pingTimer)
    const socket = this.socket
    this.socket = null
    socket?.close(1000)
  }
}
