import { useCallback, useEffect, useRef, useState } from 'react'

export type RecorderStatus = 'idle' | 'requesting' | 'recording' | 'recorded'

export type RecorderError =
  | 'unsupported' // no MediaRecorder / getUserMedia
  | 'insecure_context' // page not served over HTTPS or localhost
  | 'permission_denied'
  | 'no_microphone'
  | 'mic_busy' // another app holds the microphone
  | 'recording_failed'

export type StopReason = 'user' | 'limit' | 'silence'

/** Decided limit: 60 s per question (matches backend MAX_AUDIO_SECONDS). */
export const MAX_RECORDING_MS = 60_000

/** Level (dBFS) above which the microphone counts as hearing speech. */
export const SPEECH_LEVEL_DBFS = -45
/** Silence detection never stops a recording before this. */
export const MIN_RECORDING_MS = 1_000
const LEVEL_POLL_MS = 100

/** Preferred formats, best first. All are accepted by POST /api/speech/upload. */
export const MIME_CANDIDATES = [
  'audio/webm;codecs=opus', // Chrome, Edge, Android Chrome
  'audio/ogg;codecs=opus', // Firefox
  'audio/mp4', // Safari / iOS
  'audio/webm',
  'audio/ogg',
] as const

export interface Recording {
  blob: Blob
  /** Object URL for local playback. Revoked automatically when replaced or unmounted. */
  url: string
  mimeType: string
  durationMs: number
}

export interface UseAudioRecorderOptions {
  maxDurationMs?: number
  /** Awaited after mic permission is granted and before recording starts (e.g. a start cue). */
  beforeStart?: () => Promise<void> | void
  /** Event callbacks (called from event handlers, never during render). */
  onRequesting?: () => void
  onStart?: () => void
  onStop?: (recording: Recording, reason: StopReason) => void
  onError?: (error: RecorderError) => void
  /** Called once per recording when this much time remains. */
  warnBeforeMs?: number
  onTimeWarning?: (remainingMs: number) => void
  /**
   * Stop automatically after this much silence, once speech has been heard
   * (stopReason = 'silence'). Off when undefined or when Web Audio is unavailable.
   */
  silenceStopMs?: number
}

/**
 * Watches the microphone level and calls onSilence after `silenceMs` of quiet that follows
 * speech. Returns a cleanup function. Uses Web Audio; does nothing if it is unavailable.
 */
export function watchForSilence(
  stream: MediaStream,
  silenceMs: number,
  onSilence: () => void,
): () => void {
  const Ctor =
    window.AudioContext ??
    (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
  if (!Ctor) return () => {}
  let context: AudioContext
  try {
    context = new Ctor()
  } catch {
    return () => {}
  }
  const analyser = context.createAnalyser()
  analyser.fftSize = 2048
  context.createMediaStreamSource(stream).connect(analyser)
  const samples = new Float32Array(analyser.fftSize)
  const startedAt = Date.now()
  let heardSpeech = false
  let lastSpeechAt = startedAt

  const timer = window.setInterval(() => {
    analyser.getFloatTimeDomainData(samples)
    let sum = 0
    for (const s of samples) sum += s * s
    const dbfs = 10 * Math.log10(sum / samples.length + 1e-12)
    const now = Date.now()
    if (dbfs > SPEECH_LEVEL_DBFS) {
      heardSpeech = true
      lastSpeechAt = now
    } else if (
      heardSpeech &&
      now - lastSpeechAt >= silenceMs &&
      now - startedAt >= MIN_RECORDING_MS
    ) {
      window.clearInterval(timer)
      onSilence()
    }
  }, LEVEL_POLL_MS)

  return () => {
    window.clearInterval(timer)
    void context.close().catch(() => {})
  }
}

export function pickMimeType(): string {
  if (typeof MediaRecorder === 'undefined' || typeof MediaRecorder.isTypeSupported !== 'function') {
    return ''
  }
  return MIME_CANDIDATES.find((type) => MediaRecorder.isTypeSupported(type)) ?? ''
}

export function getSupportError(): RecorderError | null {
  if (window.isSecureContext === false) return 'insecure_context'
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
    return 'unsupported'
  }
  return null
}

export function mapGetUserMediaError(err: unknown): RecorderError {
  const name = err instanceof Error || err instanceof DOMException ? err.name : ''
  switch (name) {
    case 'NotAllowedError':
    case 'PermissionDeniedError':
    case 'SecurityError':
      return 'permission_denied'
    case 'NotFoundError':
    case 'DevicesNotFoundError':
    case 'OverconstrainedError':
      return 'no_microphone'
    case 'NotReadableError':
    case 'TrackStartError':
    case 'AbortError':
      return 'mic_busy'
    default:
      return 'recording_failed'
  }
}

/**
 * Microphone recording with MediaRecorder.
 *
 * - Permission is requested only when start() is called.
 * - The microphone is released as soon as recording stops (browser mic indicator turns off).
 * - Recording stops automatically at maxDurationMs (stopReason = 'limit').
 * - Audio stays in browser memory only; nothing is uploaded until the caller does so.
 */
export function useAudioRecorder(options: UseAudioRecorderOptions = {}) {
  const { maxDurationMs = MAX_RECORDING_MS, warnBeforeMs } = options

  const [status, setStatus] = useState<RecorderStatus>('idle')
  const [error, setError] = useState<RecorderError | null>(null)
  const [recording, setRecording] = useState<Recording | null>(null)
  const [stopReason, setStopReason] = useState<StopReason | null>(null)
  const [elapsedMs, setElapsedMs] = useState(0)

  // Latest callbacks, so async flows never call a stale closure.
  const callbacks = useRef(options)
  useEffect(() => {
    callbacks.current = options
  })

  const recorderRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const urlRef = useRef<string | null>(null)
  const timersRef = useRef<{ limit?: number; tick?: number }>({})
  const silenceWatchRef = useRef<(() => void) | null>(null)
  const reasonRef = useRef<StopReason>('user')
  const busyRef = useRef(false)
  const mountedRef = useRef(false)

  const fail = useCallback((code: RecorderError) => {
    setError(code)
    setStatus(urlRef.current ? 'recorded' : 'idle')
    callbacks.current.onError?.(code)
  }, [])

  const releaseMic = useCallback(() => {
    silenceWatchRef.current?.()
    silenceWatchRef.current = null
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
    window.clearTimeout(timersRef.current.limit)
    window.clearInterval(timersRef.current.tick)
    timersRef.current = {}
  }, [])

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      const recorder = recorderRef.current
      if (recorder && recorder.state !== 'inactive') {
        recorder.onstop = null
        recorder.stop()
      }
      recorderRef.current = null
      busyRef.current = false
      releaseMic()
      if (urlRef.current) URL.revokeObjectURL(urlRef.current)
      urlRef.current = null
    }
  }, [releaseMic])

  const stopWith = useCallback((reason: StopReason) => {
    const recorder = recorderRef.current
    if (!recorder || recorder.state === 'inactive') return
    reasonRef.current = reason
    recorder.stop()
  }, [])

  const start = useCallback(async () => {
    if (busyRef.current) return
    const supportError = getSupportError()
    if (supportError) {
      fail(supportError)
      return
    }
    busyRef.current = true
    setError(null)
    setStatus('requesting')
    callbacks.current.onRequesting?.()

    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
      })
    } catch (err) {
      busyRef.current = false
      if (mountedRef.current) fail(mapGetUserMediaError(err))
      return
    }
    if (!mountedRef.current) {
      stream.getTracks().forEach((track) => track.stop())
      busyRef.current = false
      return
    }
    streamRef.current = stream

    try {
      await callbacks.current.beforeStart?.()
    } catch {
      // A failed cue must never block recording.
    }
    if (!mountedRef.current) {
      releaseMic()
      busyRef.current = false
      return
    }

    const mimeType = pickMimeType()
    let recorder: MediaRecorder
    try {
      recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream)
    } catch {
      releaseMic()
      busyRef.current = false
      fail('recording_failed')
      return
    }

    const chunks: Blob[] = []
    let startedAt = 0
    let failed = false
    let warned = false

    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data)
    }
    recorder.onerror = () => {
      failed = true
    }
    recorder.onstop = () => {
      const durationMs = Date.now() - startedAt
      releaseMic()
      recorderRef.current = null
      busyRef.current = false
      if (!mountedRef.current) return

      const type = recorder.mimeType || mimeType || 'audio/webm'
      const blob = new Blob(chunks, { type })
      if (failed || blob.size === 0) {
        fail('recording_failed')
        return
      }
      if (urlRef.current) URL.revokeObjectURL(urlRef.current)
      const url = URL.createObjectURL(blob)
      urlRef.current = url
      const result: Recording = { blob, url, mimeType: type, durationMs }
      setRecording(result)
      setStopReason(reasonRef.current)
      setElapsedMs(durationMs)
      setStatus('recorded')
      callbacks.current.onStop?.(result, reasonRef.current)
    }

    recorderRef.current = recorder
    reasonRef.current = 'user'
    setStopReason(null)
    recorder.start(250) // timeslice: deliver data every 250 ms instead of only at stop
    startedAt = Date.now()
    setElapsedMs(0)
    setStatus('recording')
    callbacks.current.onStart?.()

    timersRef.current.limit = window.setTimeout(() => stopWith('limit'), maxDurationMs)
    const { silenceStopMs } = callbacks.current
    if (silenceStopMs !== undefined) {
      silenceWatchRef.current = watchForSilence(stream, silenceStopMs, () => stopWith('silence'))
    }
    timersRef.current.tick = window.setInterval(() => {
      const elapsed = Date.now() - startedAt
      setElapsedMs(elapsed)
      const remaining = maxDurationMs - elapsed
      if (!warned && warnBeforeMs !== undefined && remaining <= warnBeforeMs && remaining > 0) {
        warned = true
        callbacks.current.onTimeWarning?.(remaining)
      }
    }, 250)
  }, [fail, maxDurationMs, warnBeforeMs, releaseMic, stopWith])

  const stop = useCallback(() => stopWith('user'), [stopWith])

  return { status, error, recording, stopReason, elapsedMs, maxDurationMs, start, stop }
}
