import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { error, installFakeServer } from '../test/fakeServer'
import { installMediaMocks, uninstallMediaMocks } from '../test/mediaMocks'
import { speakGuide, stopGuideVoice } from './guideVoice'

let server: ReturnType<typeof installFakeServer>

beforeEach(() => {
  installMediaMocks()
  server = installFakeServer({ 'POST /api/speech/synthesize': { status: 200, body: {} } })
})

afterEach(() => {
  stopGuideVoice()
  uninstallMediaMocks()
  vi.unstubAllGlobals()
})

describe('guide voice', () => {
  it('synthesizes each phrase once and replays it from memory', async () => {
    speakGuide('Learn by voice, link.', 'en')
    await vi.waitFor(() => expect(HTMLMediaElement.prototype.play).toHaveBeenCalledTimes(1))

    speakGuide('Learn by voice, link.', 'en')
    await vi.waitFor(() => expect(HTMLMediaElement.prototype.play).toHaveBeenCalledTimes(2))
    expect(server.callsTo('POST /api/speech/synthesize')).toHaveLength(1)
    expect(server.callsTo('POST /api/speech/synthesize')[0].body).toEqual({
      text: 'Learn by voice, link.',
      language: 'en',
    })
  })

  it('keeps Burmese and English phrases apart', async () => {
    speakGuide('ပင်မစာမျက်နှာ။', 'my')
    speakGuide('Home page.', 'en')
    await vi.waitFor(() => expect(server.callsTo('POST /api/speech/synthesize')).toHaveLength(2))
    const languages = server
      .callsTo('POST /api/speech/synthesize')
      .map((call) => (call.body as { language: string }).language)
    expect(languages.sort()).toEqual(['en', 'my'])
  })

  it('ignores empty text and stops speaking on request', async () => {
    speakGuide('   ', 'en')
    expect(server.callsTo('POST /api/speech/synthesize')).toHaveLength(0)
    speakGuide('Settings, link.', 'en')
    await vi.waitFor(() => expect(server.callsTo('POST /api/speech/synthesize')).toHaveLength(1))
    stopGuideVoice()
    expect(HTMLMediaElement.prototype.pause).toHaveBeenCalled()
  })

  // Last on purpose: the 429 cooldown is module state and must not leak into other tests.
  it('backs off after a 429 instead of requesting every phrase, but still plays cached ones', async () => {
    const busy = installFakeServer({
      'POST /api/speech/synthesize': error(429, 'rate_limited', { 'Retry-After': '30' }),
    })
    speakGuide('A brand-new phrase.', 'en')
    await vi.waitFor(() => expect(busy.callsTo('POST /api/speech/synthesize')).toHaveLength(1))
    // Let the 429 response be processed (that is what starts the cooldown).
    await new Promise((resolve) => setTimeout(resolve, 150))

    // During cooldown a new phrase is skipped silently — no further request is fired.
    speakGuide('Another new phrase.', 'en')
    await new Promise((resolve) => setTimeout(resolve, 150))
    expect(busy.callsTo('POST /api/speech/synthesize')).toHaveLength(1)

    // A phrase synthesized earlier (first test) still plays from memory.
    const plays = vi.mocked(HTMLMediaElement.prototype.play).mock.calls.length
    speakGuide('Learn by voice, link.', 'en')
    await vi.waitFor(() =>
      expect(vi.mocked(HTMLMediaElement.prototype.play).mock.calls.length).toBeGreaterThan(plays),
    )
    expect(busy.callsTo('POST /api/speech/synthesize')).toHaveLength(1)
  })
})
