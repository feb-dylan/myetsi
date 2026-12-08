import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  WakeWordListener,
  containsWakeWord,
  normalizeWakeText,
  wakeWordSupported,
} from './wakeWord'

class FakeRecognition {
  static instances: FakeRecognition[] = []
  lang = ''
  continuous = false
  interimResults = false
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null =
    null
  onerror: ((event: { error: string }) => void) | null = null
  onend: (() => void) | null = null
  starts = 0
  stops = 0

  constructor() {
    FakeRecognition.instances.push(this)
  }

  start() {
    this.starts += 1
  }

  stop() {
    this.stops += 1
  }

  abort() {
    this.stops += 1
  }

  hear(text: string) {
    this.onresult?.({ results: [[{ transcript: text }]] })
  }
}

function installFakeRecognition() {
  FakeRecognition.instances = []
  Object.defineProperty(window, 'SpeechRecognition', {
    value: FakeRecognition,
    configurable: true,
  })
}

afterEach(() => {
  vi.useRealTimers()
  Object.defineProperty(window, 'SpeechRecognition', {
    value: undefined,
    configurable: true,
  })
})

describe('wake word', () => {
  it('is unsupported when the browser has no SpeechRecognition', () => {
    expect(wakeWordSupported()).toBe(false)
  })

  it('matches the wake phrases in Burmese and English', () => {
    expect(containsWakeWord('MyETSI')).toBe(true)
    expect(containsWakeWord('Myet si')).toBe(true)
    expect(containsWakeWord('hey myet si open history')).toBe(true)
    expect(containsWakeWord('my etsy')).toBe(true)
    expect(containsWakeWord('မျက်စိ')).toBe(true)
    expect(containsWakeWord('မိုင်အက်စီ')).toBe(true)
    expect(containsWakeWord('biology ဘာသာရပ်')).toBe(false)
    expect(containsWakeWord('myets')).toBe(false)
    expect(normalizeWakeText('  Hello!!  ')).toBe('hello')
  })

  it('fires onWake once and does not restart after detection', () => {
    vi.useFakeTimers()
    installFakeRecognition()
    expect(wakeWordSupported()).toBe(true)
    const onWake = vi.fn()
    const listener = new WakeWordListener('my-MM', onWake)
    listener.start()
    const recognition = FakeRecognition.instances[0]
    recognition.hear('hello')
    expect(onWake).not.toHaveBeenCalled()
    recognition.hear('myetsi')
    expect(onWake).toHaveBeenCalledTimes(1)
    recognition.onend?.()
    vi.advanceTimersByTime(1_000)
    expect(FakeRecognition.instances).toHaveLength(1)
  })

  it('restarts itself after the browser ends recognition', () => {
    vi.useFakeTimers()
    installFakeRecognition()
    const listener = new WakeWordListener('en-US', vi.fn())
    listener.start()
    FakeRecognition.instances[0].onend?.()
    vi.advanceTimersByTime(800)
    expect(FakeRecognition.instances).toHaveLength(2)
    listener.stop()
  })
})
