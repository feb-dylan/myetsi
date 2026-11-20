import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { playEarcon } from '../../accessibility/earcons'
import { LiveAnnouncer } from '../../accessibility/LiveAnnouncer'
import { ShortcutHelp } from './ShortcutHelp'
import { VoiceControls } from './VoiceControls'
import { domError, installMediaMocks, uninstallMediaMocks } from '../../test/mediaMocks'

vi.mock('../../accessibility/earcons', () => ({ playEarcon: vi.fn(() => Promise.resolve()) }))

const L = {
  record: 'အသံဖမ်းရန်',
  stop: 'အသံဖမ်းခြင်း ရပ်ရန်',
  play: 'ပြန်နားထောင်ရန်',
  pause: 'ခဏရပ်ရန်',
  replay: 'အစမှ ပြန်ဖွင့်ရန်',
  send: 'ပို့ရန်',
}

function renderLearning() {
  return render(
    // Review mode (no onRecorded): record, play back, then Send. The Learning page uses the
    // hands-free mode instead; LearningPage.test.tsx covers that.
    <>
      <LiveAnnouncer />
      <VoiceControls />
      <ShortcutHelp />
    </>,
  )
}

const status = () => screen.getByTestId('voice-status')
const recordButton = () => screen.getByRole('button', { name: new RegExp(`${L.record}|${L.stop}`) })

async function recordAndStop(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: L.record }))
  await screen.findByRole('button', { name: L.stop })
  await user.click(screen.getByRole('button', { name: L.stop }))
  await screen.findByRole('button', { name: L.play })
}

beforeEach(() => {
  vi.mocked(playEarcon).mockClear()
})

afterEach(() => {
  uninstallMediaMocks()
})

describe('VoiceControls', () => {
  it('starts idle with only the Record button and the shortcut on it', () => {
    installMediaMocks()
    renderLearning()
    expect(status()).toHaveTextContent('အသံဖမ်းရန် အသင့်ဖြစ်ပါပြီ')
    expect(screen.getByRole('button', { name: L.record })).toHaveAttribute(
      'aria-keyshortcuts',
      'Alt+Shift+R',
    )
    expect(screen.queryByRole('button', { name: L.play })).not.toBeInTheDocument()
  })

  it('one toggle button: same element, focus kept, label changes Record → Stop → Record', async () => {
    installMediaMocks()
    const user = userEvent.setup()
    renderLearning()
    const button = recordButton()

    await user.click(button)
    await screen.findByRole('button', { name: L.stop })
    expect(recordButton()).toBe(button)
    expect(button).toHaveFocus()
    expect(status()).toHaveTextContent('အသံဖမ်းနေပါသည်')

    await user.click(button)
    await screen.findByRole('button', { name: L.record })
    expect(recordButton()).toBe(button)
    expect(button).toHaveFocus()
  })

  it('plays start and stop earcons around the recording', async () => {
    installMediaMocks()
    const user = userEvent.setup()
    renderLearning()
    await recordAndStop(user)
    expect(vi.mocked(playEarcon).mock.calls.map((c) => c[0])).toEqual(['start', 'stop'])
  })

  it('after recording: announces duration and shows play, replay and send in a group', async () => {
    installMediaMocks()
    const user = userEvent.setup()
    renderLearning()
    await recordAndStop(user)

    expect(status()).toHaveTextContent('အသံဖမ်းပြီးပါပြီ')
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('အသံဖမ်းပြီးပါပြီ'))
    const group = screen.getByRole('group', { name: 'ဖမ်းထားသော အသံ' })
    expect(group).toContainElement(screen.getByRole('button', { name: L.play }))
    expect(group).toContainElement(screen.getByRole('button', { name: L.replay }))
    expect(group).toContainElement(screen.getByRole('button', { name: L.send }))
  })

  it('play toggles to pause and announces pause', async () => {
    installMediaMocks()
    const user = userEvent.setup()
    renderLearning()
    await recordAndStop(user)

    await user.click(screen.getByRole('button', { name: L.play }))
    expect(await screen.findByRole('button', { name: L.pause })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: L.pause }))
    expect(await screen.findByRole('button', { name: L.play })).toBeInTheDocument()
    expect(status()).toHaveTextContent('ခဏရပ်ထားပါသည်')
  })

  it('announces microphone permission denial assertively with an error cue', async () => {
    installMediaMocks({ getUserMediaError: domError('NotAllowedError') })
    const user = userEvent.setup()
    renderLearning()
    await user.click(screen.getByRole('button', { name: L.record }))

    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('မိုက်ခရိုဖုန်း အသုံးပြုခွင့် ပိတ်ထားပါသည်'),
    )
    expect(playEarcon).toHaveBeenCalledWith('error')
    expect(screen.getByRole('button', { name: L.record })).toBeInTheDocument()
  })

  function transcriptResponse(text: string) {
    return new Response(
      JSON.stringify({
        text,
        syllables: [text],
        language: 'my',
        status: 'completed',
        duration_seconds: 1.2,
        processing_ms: 150,
        engine: 'fake',
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    )
  }

  it('transcribes the recording, shows the Burmese text and announces it', async () => {
    installMediaMocks()
    // The tutor request stays pending, so the transcript announcement is the last one.
    const fetchMock = vi.fn((url: string) =>
      url === '/api/speech/transcribe'
        ? Promise.resolve(transcriptResponse('ဓာတ်ပုံဆိုတာဘာလဲ'))
        : new Promise<Response>(() => {}),
    )
    vi.stubGlobal('fetch', fetchMock)
    const user = userEvent.setup()
    renderLearning()
    await recordAndStop(user)

    await user.click(screen.getByRole('button', { name: L.send }))

    const transcript = await screen.findByTestId('transcript')
    expect(transcript).toHaveTextContent('ဓာတ်ပုံဆိုတာဘာလဲ')
    expect(transcript).toHaveAttribute('lang', 'my')
    expect(screen.getByRole('region', { name: 'သင်ပြောခဲ့သည်' })).toContainElement(transcript)
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('သင်ပြောခဲ့သည်မှာ- ဓာတ်ပုံဆိုတာဘာလဲ'),
    )
    const [url] = fetchMock.mock.calls[0] as unknown as [string]
    expect(url).toBe('/api/speech/transcribe')
  })

  it('announces that recognition is in progress (it can take seconds)', async () => {
    installMediaMocks()
    let resolve: (r: Response) => void = () => {}
    vi.stubGlobal('fetch', () => new Promise<Response>((r) => (resolve = r)))
    const user = userEvent.setup()
    renderLearning()
    await recordAndStop(user)

    await user.click(screen.getByRole('button', { name: L.send }))
    expect(status()).toHaveTextContent('စာသားအဖြစ် ပြောင်းနေပါသည်')
    expect(screen.getByRole('button', { name: 'စာသားပြောင်းနေသည်…' })).toHaveAttribute(
      'aria-busy',
      'true',
    )
    await act(async () => resolve(transcriptResponse('စီ')))
    expect(await screen.findByTestId('transcript')).toHaveTextContent('စီ')
  })

  it('clears the previous transcript when a new recording starts', async () => {
    installMediaMocks()
    vi.stubGlobal('fetch', () => Promise.resolve(transcriptResponse('ပထမ')))
    const user = userEvent.setup()
    renderLearning()
    await recordAndStop(user)
    await user.click(screen.getByRole('button', { name: L.send }))
    await screen.findByTestId('transcript')

    await user.click(screen.getByRole('button', { name: L.record }))
    await screen.findByRole('button', { name: L.stop })
    expect(screen.queryByTestId('transcript')).not.toBeInTheDocument()
  })

  it.each([
    ['no_speech', 'စကားသံ မကြားရပါ'],
    ['asr_unavailable', 'အသုံးမပြုနိုင်ပါ'],
  ])('announces the %s error in Burmese', async (code, expected) => {
    installMediaMocks()
    vi.stubGlobal('fetch', () =>
      Promise.resolve(
        new Response(JSON.stringify({ detail: { code, message: 'x' } }), {
          status: code === 'asr_unavailable' ? 503 : 422,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    )
    const user = userEvent.setup()
    renderLearning()
    await recordAndStop(user)
    await user.click(screen.getByRole('button', { name: L.send }))
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(expected))
    expect(screen.queryByTestId('transcript')).not.toBeInTheDocument()
  })

  it('announces upload errors from the backend code', async () => {
    installMediaMocks()
    vi.stubGlobal('fetch', () =>
      Promise.resolve(
        new Response(JSON.stringify({ detail: { code: 'too_large', message: 'x' } }), {
          status: 413,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    )
    const user = userEvent.setup()
    renderLearning()
    await recordAndStop(user)

    await user.click(screen.getByRole('button', { name: L.send }))
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('အရွယ်အစား ကြီးလွန်းပါသည်'))
  })

  describe('keyboard shortcuts', () => {
    it('Alt+Shift+R starts recording and Escape stops it, from anywhere on the page', async () => {
      installMediaMocks()
      const user = userEvent.setup()
      renderLearning()

      await user.keyboard('{Alt>}{Shift>}r{/Shift}{/Alt}')
      expect(await screen.findByRole('button', { name: L.stop })).toBeInTheDocument()

      await user.keyboard('{Escape}')
      expect(await screen.findByRole('button', { name: L.play })).toBeInTheDocument()
    })

    it('plain R (screen-reader quick-nav key) does nothing', async () => {
      const { getUserMedia } = installMediaMocks()
      const user = userEvent.setup()
      renderLearning()
      await user.keyboard('r')
      await act(async () => {})
      expect(getUserMedia).not.toHaveBeenCalled()
    })

    it('Alt+Shift+P plays the recording', async () => {
      installMediaMocks()
      const user = userEvent.setup()
      renderLearning()
      await recordAndStop(user)
      await user.keyboard('{Alt>}{Shift>}p{/Shift}{/Alt}')
      expect(await screen.findByRole('button', { name: L.pause })).toBeInTheDocument()
    })

    it('lists the shortcuts on the page', () => {
      installMediaMocks()
      renderLearning()
      const help = screen.getByRole('region', { name: 'ကီးဘုတ် ဖြတ်လမ်းများ' })
      expect(help).toHaveTextContent('Alt + Shift + R')
      expect(help).toHaveTextContent('Escape')
    })
  })
})
