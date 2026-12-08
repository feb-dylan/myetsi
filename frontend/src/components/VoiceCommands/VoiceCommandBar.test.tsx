import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { LiveAnnouncer } from '../../accessibility/LiveAnnouncer'
import i18n from '../../i18n'
import { expectNoAxeViolations } from '../../test/axe'
import { installFakeServer } from '../../test/fakeServer'
import { FakeMediaRecorder, installMediaMocks } from '../../test/mediaMocks'
import { subscribeAppCommands, type AppCommandEvent } from '../../services/voiceCommands'
import { VoiceCommandBar } from './VoiceCommandBar'

vi.mock('../../accessibility/earcons', () => ({ playEarcon: vi.fn(() => Promise.resolve()) }))

const t = (key: string, params: Record<string, unknown> = {}) => i18n.t(key, params)

class FakeWakeRecognition {
  static instances: FakeWakeRecognition[] = []
  lang = ''
  continuous = false
  interimResults = false
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null =
    null
  onerror: ((event: { error: string }) => void) | null = null
  onend: (() => void) | null = null

  constructor() {
    FakeWakeRecognition.instances.push(this)
  }

  start() {}
  stop() {}
  abort() {}

  hear(text: string) {
    this.onresult?.({ results: [[{ transcript: text }]] })
  }
}

function installFakeWakeRecognition() {
  FakeWakeRecognition.instances = []
  Object.defineProperty(window, 'SpeechRecognition', {
    value: FakeWakeRecognition,
    configurable: true,
  })
}

function removeFakeWakeRecognition() {
  Object.defineProperty(window, 'SpeechRecognition', { value: undefined, configurable: true })
}

function LocationDisplay() {
  const loc = useLocation()
  return (
    <p data-testid="loc">
      {loc.pathname}
      {loc.search}
    </p>
  )
}

function renderCommandBar(initialPath = '/') {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <Routes>
        <Route
          path="*"
          element={
            <>
              <main>
                <LocationDisplay />
              </main>
              <footer>
                <VoiceCommandBar />
              </footer>
              <LiveAnnouncer />
            </>
          }
        />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  window.localStorage.clear()
})

describe('VoiceCommandBar', () => {
  it('runs a typed Burmese/English command to pick a subject and navigate to /learn', async () => {
    const user = userEvent.setup()
    installFakeServer({
      'POST /api/voice/command/match': {
        status: 200,
        body: {
          recognized: true,
          action: 'subject',
          target: 'biology',
          transcript: 'ဇီဝဗေဒ',
          confidence: 1,
        },
      },
    })
    renderCommandBar('/')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.showHelp') }))
    await user.type(screen.getByLabelText(t('voiceCommands.typeLabel')), 'ဇီဝဗေဒ')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.runText') }))

    await waitFor(() => expect(screen.getByTestId('loc')).toHaveTextContent('/learn'))
    expect(window.localStorage.getItem('myetsi.subject')).toBe('biology')
    expect(screen.getByTestId('voice-command-feedback')).toHaveTextContent('ဇီဝဗေဒ')
    await expectNoAxeViolations()
  })

  it('records a spoken command via Alt+Shift+V and launches study action', async () => {
    const user = userEvent.setup()
    installMediaMocks()
    const server = installFakeServer({
      'POST /api/voice/command': {
        status: 200,
        body: {
          recognized: true,
          action: 'study_action',
          target: 'quiz',
          transcript: 'စာမေးပွဲ',
          confidence: 1,
        },
      },
    })
    renderCommandBar('/')

    await user.keyboard('{Alt>}{Shift>}v{/Shift}{/Alt}')
    const btn = await screen.findByRole('button', { name: t('voiceCommands.stopButton') })
    expect(btn).toHaveFocus()
    expect(btn).toHaveAttribute('aria-pressed', 'true')

    act(() => FakeMediaRecorder.instances.at(-1)?.stop())

    await waitFor(() => expect(server.callsTo('POST /api/voice/command')).toHaveLength(1))
    await waitFor(() => expect(screen.getByTestId('loc')).toHaveTextContent('/study?action=quiz'))
  })

  it('announces when a spoken or typed command is not recognized', async () => {
    const user = userEvent.setup()
    installFakeServer({
      'POST /api/voice/command/match': {
        status: 200,
        body: {
          recognized: false,
          action: null,
          target: null,
          transcript: 'unknown phrase',
          confidence: 0,
        },
      },
    })
    renderCommandBar('/')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.showHelp') }))
    await user.type(screen.getByLabelText(t('voiceCommands.typeLabel')), 'unknown phrase')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.runText') }))

    expect(await screen.findByTestId('voice-command-feedback')).toHaveTextContent('unknown phrase')
  })

  it('disables the wake word toggle where the browser does not support it', async () => {
    renderCommandBar('/')
    expect(screen.getByRole('button', { name: t('voiceCommands.wakeOff') })).toBeDisabled()
    expect(screen.getByText(t('voiceCommands.wakeUnsupported'))).toBeInTheDocument()
    await expectNoAxeViolations()
  })

  it('asks for a spoken yes before starting a new conversation', async () => {
    const user = userEvent.setup()
    const events: AppCommandEvent[] = []
    const unsubscribe = subscribeAppCommands((event) => events.push(event))
    installFakeServer({
      'POST /api/voice/command/match': (body) => {
        const text = (body as { text: string }).text
        return text === 'yes'
          ? {
              status: 200,
              body: { recognized: false, transcript: 'yes', confidence: 0, language: 'my' },
            }
          : {
              status: 200,
              body: {
                recognized: true,
                transcript: text,
                action: 'playback',
                target: 'new_conversation',
                confidence: 1,
                language: 'my',
              },
            }
      },
    })
    renderCommandBar('/')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.showHelp') }))
    await user.type(screen.getByLabelText(t('voiceCommands.typeLabel')), 'new conversation')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.runText') }))

    await waitFor(() =>
      expect(screen.getByTestId('voice-command-feedback')).toHaveTextContent(
        t('voiceCommands.confirmPrompt', { text: 'new conversation' }),
      ),
    )
    expect(events.some((e) => e.target === 'new_conversation')).toBe(false)

    await user.type(screen.getByLabelText(t('voiceCommands.typeLabel')), 'yes')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.runText') }))

    await waitFor(() =>
      expect(events).toContainEqual({ action: 'playback', target: 'new_conversation' }),
    )
    expect(screen.getByTestId('voice-command-feedback')).toHaveTextContent(
      t('voiceCommands.confirmed', { text: 'new conversation' }),
    )
    unsubscribe()
  })

  it('sends an unmatched utterance to the tutor as a question on /learn', async () => {
    const user = userEvent.setup()
    const events: AppCommandEvent[] = []
    const unsubscribe = subscribeAppCommands((event) => events.push(event))
    installFakeServer({
      'POST /api/voice/command/match': (body) => ({
        status: 200,
        body: {
          recognized: false,
          transcript: (body as { text: string }).text,
          confidence: 0,
          language: 'my',
        },
      }),
    })
    renderCommandBar('/learn')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.showHelp') }))
    await user.type(screen.getByLabelText(t('voiceCommands.typeLabel')), 'photosynthesis ဆိုတာဘာလဲ')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.runText') }))

    await waitFor(() =>
      expect(events).toContainEqual({
        action: 'question',
        target: 'photosynthesis ဆိုတာဘာလဲ',
      }),
    )
    unsubscribe()
  })

  it('routes quiz controls to the quiz runner on /study', async () => {
    const user = userEvent.setup()
    const events: AppCommandEvent[] = []
    const unsubscribe = subscribeAppCommands((event) => events.push(event))
    installFakeServer({
      'POST /api/voice/command/match': {
        status: 200,
        body: {
          recognized: true,
          transcript: 'next question',
          action: 'playback',
          target: 'next',
          confidence: 1,
          language: 'en',
        },
      },
    })
    renderCommandBar('/study')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.showHelp') }))
    await user.type(screen.getByLabelText(t('voiceCommands.typeLabel')), 'next question')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.runText') }))

    await waitFor(() => expect(events).toContainEqual({ action: 'quiz_control', target: 'next' }))
    unsubscribe()
  })

  it('says it cannot log out when signed out', async () => {
    const user = userEvent.setup()
    installFakeServer({
      'POST /api/voice/command/match': {
        status: 200,
        body: {
          recognized: true,
          transcript: 'log out',
          action: 'playback',
          target: 'logout',
          confidence: 1,
          language: 'en',
        },
      },
    })
    renderCommandBar('/')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.showHelp') }))
    await user.type(screen.getByLabelText(t('voiceCommands.typeLabel')), 'log out')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.runText') }))

    await waitFor(() =>
      expect(screen.getByTestId('voice-command-feedback')).toHaveTextContent(
        t('voiceCommands.notSignedIn'),
      ),
    )
  })

  it('goes to the destination named in a long sentence', async () => {
    const user = userEvent.setup()
    installFakeServer({
      'POST /api/voice/command/match': (body) => ({
        status: 200,
        body: {
          recognized: false,
          transcript: (body as { text: string }).text,
          confidence: 0,
          language: 'en',
        },
      }),
    })
    renderCommandBar('/')
    await user.click(screen.getByRole('button', { name: t('voiceCommands.showHelp') }))
    await user.type(
      screen.getByLabelText(t('voiceCommands.typeLabel')),
      'I finished revising, please show my history and scores',
    )
    await user.click(screen.getByRole('button', { name: t('voiceCommands.runText') }))

    await waitFor(() => expect(screen.getByTestId('loc')).toHaveTextContent('/history'))
  })

  it('keeps the microphone off by default (the wake word is opt-in)', async () => {
    installFakeWakeRecognition()
    renderCommandBar('/')
    expect(FakeWakeRecognition.instances).toHaveLength(0)
    const toggle = screen.getByRole('button', { name: t('voiceCommands.wakeOff') })
    expect(toggle).toHaveAttribute('aria-pressed', 'false')
    expect(toggle).not.toBeDisabled()
    await expectNoAxeViolations()
    removeFakeWakeRecognition()
  })

  it('greets the student after the wake word, then listens', async () => {
    installMediaMocks()
    const server = installFakeServer({})
    installFakeWakeRecognition()
    window.localStorage.setItem('myetsi.wakeWord', 'true')
    renderCommandBar('/')
    const recognition = FakeWakeRecognition.instances.at(-1)
    expect(recognition).toBeDefined()
    act(() => recognition?.hear('myet si'))

    await waitFor(() =>
      expect(server.callsTo('POST /api/speech/synthesize').length).toBeGreaterThan(0),
    )
    const greeting = server.callsTo('POST /api/speech/synthesize')[0].body as { text: string }
    expect(greeting.text).toContain('သူငယ်ချင်း')
    expect(greeting.text).toContain('ဘာကူညီပေးရမလဲ')

    await waitFor(() =>
      expect(
        screen.getByRole('button', { name: t('voiceCommands.stopButton') }),
      ).toBeInTheDocument(),
    )
    removeFakeWakeRecognition()
  }, 15_000)

  it('asks once more when the first answer names no destination', async () => {
    installMediaMocks()
    let audioCalls = 0
    const server = installFakeServer({
      'POST /api/voice/command': () => {
        audioCalls += 1
        return {
          status: 200,
          body: {
            recognized: false,
            transcript: audioCalls === 1 ? 'the weather is nice today' : 'show my history please',
            confidence: 0,
            language: 'en',
          },
        }
      },
    })
    installFakeWakeRecognition()
    window.localStorage.setItem('myetsi.wakeWord', 'true')
    renderCommandBar('/')
    act(() => FakeWakeRecognition.instances.at(-1)?.hear('myet si'))

    const stopButton = () => screen.getByRole('button', { name: t('voiceCommands.stopButton') })
    const stopListening = async () => {
      await waitFor(() => expect(stopButton()).toBeInTheDocument())
      act(() => FakeMediaRecorder.instances.at(-1)?.stop())
    }

    await stopListening()
    await waitFor(() =>
      expect(
        server
          .callsTo('POST /api/speech/synthesize')
          .some((call) => (call.body as { text: string }).text.includes('ဘယ်ကိုသွားချင်ပါသလဲ')),
      ).toBe(true),
    )

    await stopListening()
    await waitFor(() => expect(screen.getByTestId('loc')).toHaveTextContent('/history'))
    removeFakeWakeRecognition()
  }, 20_000)
})
