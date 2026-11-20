import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  domError,
  FakeMediaRecorder,
  installMediaMocks,
  uninstallMediaMocks,
} from '../test/mediaMocks'
import {
  mapGetUserMediaError,
  pickMimeType,
  useAudioRecorder,
  watchForSilence,
} from './useAudioRecorder'

afterEach(() => {
  vi.useRealTimers()
  uninstallMediaMocks()
})

async function startRecording(result: { current: ReturnType<typeof useAudioRecorder> }) {
  await act(async () => {
    await result.current.start()
  })
}

describe('useAudioRecorder', () => {
  it('does not ask for the microphone until start() is called', () => {
    const { getUserMedia } = installMediaMocks()
    const { result } = renderHook(() => useAudioRecorder())
    expect(result.current.status).toBe('idle')
    expect(getUserMedia).not.toHaveBeenCalled()
  })

  it('records, stops, produces a blob and releases the microphone', async () => {
    const { getUserMedia, trackStop } = installMediaMocks()
    const beforeStart = vi.fn()
    const { result } = renderHook(() => useAudioRecorder({ beforeStart }))

    await startRecording(result)
    expect(getUserMedia).toHaveBeenCalledOnce()
    expect(beforeStart).toHaveBeenCalledOnce()
    expect(result.current.status).toBe('recording')

    act(() => result.current.stop())
    expect(result.current.status).toBe('recorded')
    expect(result.current.stopReason).toBe('user')
    expect(result.current.recording?.mimeType).toBe('audio/webm;codecs=opus')
    expect(result.current.recording?.blob.size).toBeGreaterThan(0)
    expect(result.current.recording?.url).toMatch(/^blob:/)
    expect(trackStop).toHaveBeenCalled()
  })

  it('stops automatically at the time limit', async () => {
    vi.useFakeTimers()
    installMediaMocks()
    const { result } = renderHook(() => useAudioRecorder({ maxDurationMs: 60_000 }))
    await startRecording(result)

    act(() => vi.advanceTimersByTime(59_000))
    expect(result.current.status).toBe('recording')
    expect(result.current.elapsedMs).toBeGreaterThanOrEqual(58_000)

    act(() => vi.advanceTimersByTime(1_000))
    expect(result.current.status).toBe('recorded')
    expect(result.current.stopReason).toBe('limit')
  })

  it.each([
    ['NotAllowedError', 'permission_denied'],
    ['NotFoundError', 'no_microphone'],
    ['NotReadableError', 'mic_busy'],
    ['WeirdError', 'recording_failed'],
  ])('maps getUserMedia %s to %s', async (name, expected) => {
    installMediaMocks({ getUserMediaError: domError(name) })
    const { result } = renderHook(() => useAudioRecorder())
    await startRecording(result)
    expect(result.current.error).toBe(expected)
    expect(result.current.status).toBe('idle')
  })

  it('reports the same error twice via onError', async () => {
    installMediaMocks({ getUserMediaError: domError('NotAllowedError') })
    const onError = vi.fn()
    const { result } = renderHook(() => useAudioRecorder({ onError }))
    await startRecording(result)
    await startRecording(result)
    expect(onError).toHaveBeenCalledTimes(2)
    expect(onError).toHaveBeenCalledWith('permission_denied')
  })

  it('fires onRequesting, onStart and onStop events in order', async () => {
    installMediaMocks()
    const events: string[] = []
    const { result } = renderHook(() =>
      useAudioRecorder({
        onRequesting: () => events.push('requesting'),
        beforeStart: () => {
          events.push('cue')
        },
        onStart: () => events.push('start'),
        onStop: (_rec, reason) => events.push(`stop:${reason}`),
      }),
    )
    await startRecording(result)
    act(() => result.current.stop())
    expect(events).toEqual(['requesting', 'cue', 'start', 'stop:user'])
  })

  it('warns once when the remaining time drops below warnBeforeMs', async () => {
    vi.useFakeTimers()
    installMediaMocks()
    const onTimeWarning = vi.fn()
    const { result } = renderHook(() =>
      useAudioRecorder({ maxDurationMs: 60_000, warnBeforeMs: 10_000, onTimeWarning }),
    )
    await startRecording(result)
    act(() => vi.advanceTimersByTime(49_000))
    expect(onTimeWarning).not.toHaveBeenCalled()
    act(() => vi.advanceTimersByTime(5_000))
    expect(onTimeWarning).toHaveBeenCalledOnce()
  })

  it('reports unsupported browsers without asking for permission', async () => {
    const { getUserMedia } = installMediaMocks()
    vi.stubGlobal('MediaRecorder', undefined)
    const { result } = renderHook(() => useAudioRecorder())
    await startRecording(result)
    expect(result.current.error).toBe('unsupported')
    expect(getUserMedia).not.toHaveBeenCalled()
  })

  it('reports an insecure context (plain HTTP on the phone)', async () => {
    installMediaMocks({ secure: false })
    const { result } = renderHook(() => useAudioRecorder())
    await startRecording(result)
    expect(result.current.error).toBe('insecure_context')
  })

  it('treats an empty recording as a failure', async () => {
    installMediaMocks()
    const { result } = renderHook(() => useAudioRecorder())
    await startRecording(result)
    FakeMediaRecorder.instances[0].produceEmpty = true
    act(() => result.current.stop())
    expect(result.current.error).toBe('recording_failed')
    expect(result.current.recording).toBeNull()
  })

  it('ignores a second start() while already recording', async () => {
    const { getUserMedia } = installMediaMocks()
    const { result } = renderHook(() => useAudioRecorder())
    await startRecording(result)
    await startRecording(result)
    expect(getUserMedia).toHaveBeenCalledOnce()
  })

  it('releases the microphone when unmounted mid-recording', async () => {
    const { trackStop } = installMediaMocks()
    const { result, unmount } = renderHook(() => useAudioRecorder())
    await startRecording(result)
    unmount()
    expect(trackStop).toHaveBeenCalled()
  })

  it('revokes the previous object URL when a new recording replaces it', async () => {
    installMediaMocks()
    const { result } = renderHook(() => useAudioRecorder())
    await startRecording(result)
    act(() => result.current.stop())
    const firstUrl = result.current.recording?.url
    await startRecording(result)
    act(() => result.current.stop())
    expect(URL.revokeObjectURL).toHaveBeenCalledWith(firstUrl)
  })
})

describe('pickMimeType', () => {
  afterEach(() => {
    FakeMediaRecorder.supported = new Set(['audio/webm;codecs=opus', 'audio/webm'])
  })

  it('prefers webm/opus, then ogg, then mp4 (Safari)', () => {
    installMediaMocks()
    expect(pickMimeType()).toBe('audio/webm;codecs=opus')
    FakeMediaRecorder.supported = new Set(['audio/mp4'])
    expect(pickMimeType()).toBe('audio/mp4')
  })

  it('returns empty string (browser default) when nothing matches', () => {
    installMediaMocks()
    FakeMediaRecorder.supported = new Set()
    expect(pickMimeType()).toBe('')
  })
})

describe('mapGetUserMediaError', () => {
  it('handles non-Error values', () => {
    expect(mapGetUserMediaError('nope')).toBe('recording_failed')
  })
})

describe('watchForSilence', () => {
  class FakeAnalyser {
    fftSize = 2048
    level = 0
    getFloatTimeDomainData(samples: Float32Array) {
      samples.fill(this.level)
    }
  }
  let analyser: FakeAnalyser
  const close = vi.fn(() => Promise.resolve())

  beforeEach(() => {
    vi.useFakeTimers()
    analyser = new FakeAnalyser()
    vi.stubGlobal(
      'AudioContext',
      vi.fn(function () {
        return {
          createAnalyser: () => analyser,
          createMediaStreamSource: () => ({ connect: vi.fn() }),
          close,
        }
      }),
    )
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  const stream = {} as MediaStream

  it('stops after the given silence once speech was heard', () => {
    const onSilence = vi.fn()
    const cleanup = watchForSilence(stream, 2000, onSilence)
    analyser.level = 0.1 // about -20 dBFS: speech
    vi.advanceTimersByTime(1500)
    analyser.level = 0.0001 // about -80 dBFS: silence
    vi.advanceTimersByTime(1900)
    expect(onSilence).not.toHaveBeenCalled()
    vi.advanceTimersByTime(200)
    expect(onSilence).toHaveBeenCalledTimes(1)
    cleanup()
    expect(close).toHaveBeenCalled()
  })

  it('never stops before the student has spoken', () => {
    const onSilence = vi.fn()
    watchForSilence(stream, 2000, onSilence)
    analyser.level = 0
    vi.advanceTimersByTime(30_000)
    expect(onSilence).not.toHaveBeenCalled()
  })

  it('does nothing without Web Audio', () => {
    vi.stubGlobal('AudioContext', undefined)
    const cleanup = watchForSilence(stream, 2000, vi.fn())
    expect(() => cleanup()).not.toThrow()
  })
})
