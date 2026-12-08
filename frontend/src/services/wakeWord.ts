/**
 * Wake-word listening in the browser (Chrome / Android Chrome via the Web Speech API).
 *
 * Interim recognition results are scanned locally for the wake phrase ("MyETSI");
 * only after it is heard does the app start recording and send audio to the server
 * recognizer. Where the Web Speech API is unavailable (Firefox, Safari), push-to-talk
 * (the Voice command button / Alt+Shift+V) is the fallback — the caller checks
 * `wakeWordSupported()` before enabling this listener.
 */

/**
 * Spoken forms of "MyETSI", pronounced "Myet-si" (မျက်စိ): recognition may return
 * any of these spellings depending on the browser's language model.
 */
export const WAKE_PHRASES = [
  'myetsi',
  'myet si',
  'myet see',
  'my etsi',
  'my etsy',
  'မျက်စိ',
  'မိုင်အက်စီ',
  'မိုက်အက်စီ',
] as const

interface WakeResultAlternative {
  transcript: string
}
interface WakeResult {
  0: WakeResultAlternative
  length: number
}
interface WakeResultEvent {
  results: ArrayLike<WakeResult>
}
interface WakeErrorEvent {
  error: string
}

interface WakeRecognition {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: WakeResultEvent) => void) | null
  onerror: ((event: WakeErrorEvent) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

type WakeRecognitionCtor = new () => WakeRecognition

function recognitionCtor(): WakeRecognitionCtor | undefined {
  const scope = window as unknown as {
    SpeechRecognition?: WakeRecognitionCtor
    webkitSpeechRecognition?: WakeRecognitionCtor
  }
  return scope.SpeechRecognition ?? scope.webkitSpeechRecognition
}

export function wakeWordSupported(): boolean {
  return typeof window !== 'undefined' && recognitionCtor() !== undefined
}

/** Lower-case, trim punctuation at the edges, collapse whitespace. */
export function normalizeWakeText(text: string): string {
  return text
    .trim()
    .toLowerCase()
    .replace(/[.!?,;]+$/u, '')
    .replace(/\s+/g, ' ')
}

export function containsWakeWord(text: string): boolean {
  const normalized = ` ${normalizeWakeText(text)} `
  return WAKE_PHRASES.some((phrase) =>
    phrase.includes(' ') ? normalized.includes(` ${phrase} `) : normalized.includes(phrase),
  )
}

/**
 * Continuous interim recognition; calls `onWake` once the wake phrase is heard
 * and `onDenied` when microphone permission is refused. Restarts itself after
 * the browser stops it (silence timeouts) until `stop()` is called.
 */
export class WakeWordListener {
  private recognition: WakeRecognition | null = null
  private restartTimer: number | undefined
  private stopped = true
  private readonly lang: string
  private readonly onWake: () => void
  private readonly onDenied?: () => void

  constructor(lang: string, onWake: () => void, onDenied?: () => void) {
    this.lang = lang
    this.onWake = onWake
    this.onDenied = onDenied
  }

  start(): void {
    this.stopped = false
    this.launch()
  }

  stop(): void {
    this.stopped = true
    window.clearTimeout(this.restartTimer)
    this.restartTimer = undefined
    const recognition = this.recognition
    this.recognition = null
    if (recognition) {
      try {
        recognition.abort()
      } catch {
        // already stopped
      }
    }
  }

  private scheduleRestart(): void {
    if (this.stopped || this.restartTimer !== undefined) return
    this.restartTimer = window.setTimeout(() => {
      this.restartTimer = undefined
      this.launch()
    }, 700)
  }

  private launch(): void {
    if (this.stopped || this.recognition) return
    const Ctor = recognitionCtor()
    if (!Ctor) return
    let recognition: WakeRecognition
    try {
      recognition = new Ctor()
    } catch {
      return
    }
    recognition.lang = this.lang
    recognition.continuous = true
    recognition.interimResults = true
    recognition.onresult = (event) => {
      let text = ''
      for (let i = 0; i < event.results.length; i++) {
        text += `${event.results[i][0]?.transcript ?? ''} `
      }
      if (containsWakeWord(text)) {
        this.stop()
        this.onWake()
      }
    }
    recognition.onerror = (event) => {
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        this.stopped = true
        this.onDenied?.()
      }
    }
    recognition.onend = () => {
      if (this.recognition === recognition) this.recognition = null
      this.scheduleRestart()
    }
    this.recognition = recognition
    try {
      recognition.start()
    } catch {
      this.recognition = null
      this.scheduleRestart()
    }
  }
}
