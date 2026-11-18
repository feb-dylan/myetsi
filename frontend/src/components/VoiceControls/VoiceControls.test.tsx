import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { playEarcon } from '../../accessibility/earcons'
import App from '../../App'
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
    <MemoryRouter initialEntries={['/learn']}>
      <App />
    </MemoryRouter>,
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

  it('sends the recording and announces success', async () => {
    installMediaMocks()
    const fetchMock = vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            status: 'received',
            format: 'webm',
            content_type: 'audio/webm',
            size_bytes: 8,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      ),
    )
    vi.stubGlobal('fetch', fetchMock)
    const user = userEvent.setup()
    renderLearning()
    await recordAndStop(user)

    await user.click(screen.getByRole('button', { name: L.send }))
    await waitFor(() => expect(status()).toHaveTextContent('ဆာဗာသို့ ပို့ပြီးပါပြီ'))
    expect(fetchMock).toHaveBeenCalledOnce()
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
