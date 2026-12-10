import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { installFakeServer } from '../test/fakeServer'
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
})
