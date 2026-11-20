import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { installMediaMocks, uninstallMediaMocks } from '../test/mediaMocks'
import { useAnswerAudio } from './useAnswerAudio'

const wav = () => new Blob([new Uint8Array([1])], { type: 'audio/wav' })
let audios: HTMLAudioElement[] = []

beforeEach(() => {
  installMediaMocks()
  audios = []
  const RealAudio = window.Audio
  vi.stubGlobal(
    'Audio',
    vi.fn(function () {
      const audio = new RealAudio()
      audios.push(audio)
      return audio
    }),
  )
})

afterEach(() => {
  uninstallMediaMocks()
})

/** The browser finishes playing the current segment. */
function ended() {
  act(() => audios[0].dispatchEvent(new Event('ended')))
}

describe('useAnswerAudio', () => {
  it('waits for the first segment, then plays segments in order', () => {
    const onChange = vi.fn()
    const { result } = renderHook(() => useAnswerAudio({ onChange }))
    act(() => result.current.begin(2))
    expect(result.current.state).toBe('waiting')

    act(() => result.current.add(0, wav()))
    expect(result.current.state).toBe('playing')
    expect(audios[0].src).toBe('blob:fake-1')

    ended() // segment 1 not here yet
    expect(result.current.state).toBe('waiting')
    act(() => result.current.add(1, wav()))
    expect(result.current.state).toBe('playing')
    expect(audios[0].src).toBe('blob:fake-2')

    ended()
    expect(result.current.state).toBe('ended')
    expect(onChange.mock.calls.map(([s]) => s)).toEqual([
      'waiting',
      'playing',
      'waiting',
      'playing',
      'ended',
    ])
  })

  it('skips segments that failed when the answer is finished', () => {
    const { result } = renderHook(() => useAnswerAudio())
    act(() => result.current.begin(3))
    act(() => result.current.add(0, wav()))
    act(() => result.current.add(2, wav()))
    ended()
    expect(result.current.state).toBe('waiting') // segment 1 may still come
    act(() => result.current.finish()) // it will not
    expect(result.current.state).toBe('playing')
    expect(audios[0].src).toBe('blob:fake-2')
  })

  it('finish with no audio at all goes back to idle', () => {
    const { result } = renderHook(() => useAnswerAudio())
    act(() => result.current.begin(2))
    act(() => result.current.finish())
    expect(result.current.state).toBe('idle')
    expect(result.current.hasAudio).toBe(false)
  })

  it('pause, resume, stop, repeat and toggle', () => {
    const { result } = renderHook(() => useAnswerAudio())
    act(() => result.current.begin(1))
    act(() => result.current.add(0, wav()))
    act(() => void result.current.pause())
    expect(result.current.state).toBe('paused')
    act(() => void result.current.toggle())
    expect(result.current.state).toBe('playing')
    act(() => void result.current.stop())
    expect(result.current.state).toBe('stopped')
    act(() => void result.current.toggle()) // after a stop, toggle plays again
    expect(result.current.state).toBe('playing')
    ended()
    act(() => void result.current.repeat())
    expect(result.current.state).toBe('playing')
  })

  it('stop returns false when nothing is playing', () => {
    const { result } = renderHook(() => useAnswerAudio())
    let stopped = true
    act(() => {
      stopped = result.current.stop()
    })
    expect(stopped).toBe(false)
  })

  it('a new answer replaces the previous audio', () => {
    const { result } = renderHook(() => useAnswerAudio())
    act(() => result.current.begin(1))
    act(() => result.current.add(0, wav()))
    act(() => result.current.begin(1))
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:fake-1')
    expect(result.current.state).toBe('waiting')
    expect(result.current.hasAudio).toBe(false)
  })

  it('reports blocked autoplay so the page can ask for a click', async () => {
    vi.mocked(HTMLMediaElement.prototype.play).mockRejectedValueOnce(new Error('NotAllowed'))
    const onBlocked = vi.fn()
    const { result } = renderHook(() => useAnswerAudio({ onBlocked }))
    act(() => result.current.begin(1))
    await act(async () => result.current.add(0, wav()))
    expect(onBlocked).toHaveBeenCalled()
    expect(result.current.state).toBe('paused')
  })

  it('unlock plays a silent clip (mobile autoplay)', () => {
    const { result } = renderHook(() => useAnswerAudio())
    act(() => result.current.unlock())
    expect(audios[0].src).toMatch(/^data:audio\/wav/)
    expect(HTMLMediaElement.prototype.play).toHaveBeenCalled()
  })
})
