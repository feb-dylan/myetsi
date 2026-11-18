/**
 * jsdom has no microphone, MediaRecorder, object URLs or media playback.
 * These fakes simulate them for tests.
 */
import { vi } from 'vitest'

/** First bytes of a WebM file, so the blob is also valid for the real backend sniffing. */
export const WEBM_BYTES = new Uint8Array([0x1a, 0x45, 0xdf, 0xa3, 1, 2, 3, 4])

export class FakeMediaRecorder {
  static supported = new Set(['audio/webm;codecs=opus', 'audio/webm'])
  static instances: FakeMediaRecorder[] = []
  static isTypeSupported = (type: string) => FakeMediaRecorder.supported.has(type)

  state: 'inactive' | 'recording' | 'paused' = 'inactive'
  mimeType: string
  stream: MediaStream
  ondataavailable: ((event: { data: Blob }) => void) | null = null
  onstop: (() => void) | null = null
  onerror: (() => void) | null = null
  /** Set to produce an empty recording. */
  produceEmpty = false

  constructor(stream: MediaStream, options?: { mimeType?: string }) {
    this.stream = stream
    this.mimeType = options?.mimeType ?? 'audio/webm'
    FakeMediaRecorder.instances.push(this)
  }

  start() {
    this.state = 'recording'
  }

  stop() {
    if (this.state === 'inactive') return
    this.state = 'inactive'
    const data = this.produceEmpty ? new Blob([]) : new Blob([WEBM_BYTES], { type: this.mimeType })
    this.ondataavailable?.({ data })
    this.onstop?.()
  }
}

export interface MediaMocks {
  getUserMedia: ReturnType<typeof vi.fn>
  trackStop: ReturnType<typeof vi.fn>
}

export function installMediaMocks({
  getUserMediaError,
  secure = true,
}: { getUserMediaError?: Error; secure?: boolean } = {}): MediaMocks {
  FakeMediaRecorder.instances = []
  const trackStop = vi.fn()
  const stream = { getTracks: () => [{ kind: 'audio', stop: trackStop }] } as unknown as MediaStream
  const getUserMedia = vi.fn(() =>
    getUserMediaError ? Promise.reject(getUserMediaError) : Promise.resolve(stream),
  )

  vi.stubGlobal('MediaRecorder', FakeMediaRecorder)
  Object.defineProperty(navigator, 'mediaDevices', {
    value: { getUserMedia },
    configurable: true,
  })
  Object.defineProperty(window, 'isSecureContext', { value: secure, configurable: true })

  let n = 0
  URL.createObjectURL = vi.fn(() => `blob:fake-${++n}`)
  URL.revokeObjectURL = vi.fn()

  // Media playback: fire the same events a browser would.
  vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(function (
    this: HTMLMediaElement,
  ) {
    this.dispatchEvent(new Event('play'))
    return Promise.resolve()
  })
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(function (
    this: HTMLMediaElement,
  ) {
    this.dispatchEvent(new Event('pause'))
  })

  return { getUserMedia, trackStop }
}

export function uninstallMediaMocks() {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  Reflect.deleteProperty(navigator, 'mediaDevices')
}

export function domError(name: string): Error {
  return new DOMException('mock', name)
}
