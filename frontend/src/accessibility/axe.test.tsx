/**
 * Phase 8.2: every page, in the states a student meets, passes an automatic axe-core audit
 * (labels, names, landmarks, headings, ARIA, lists, language...). Manual NVDA/TalkBack checks
 * are still needed: automatic tools find only part of the problems.
 */
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import App from '../App'
import i18n from '../i18n'
import { STORAGE_KEY } from '../services/conversationStore'
import { expectNoAxeViolations } from '../test/axe'
import { error, installFakeServer, ME_GUEST, ME_SIGNED_IN } from '../test/fakeServer'
import { FakeWebSocket, READY } from '../test/fakeWebSocket'

vi.mock('./earcons', () => ({ playEarcon: vi.fn(() => Promise.resolve()) }))

const t = (key: string, params: Record<string, unknown> = {}) => i18n.t(key, params)

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

const CONVERSATION = {
  id: 'c1',
  title: 'အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း',
  subject: 'biology',
  created_at: '2026-11-20T02:00:00Z',
  updated_at: '2026-11-20T02:30:00Z',
  question_count: 1,
}

function signedInServer() {
  return installFakeServer({
    'GET /api/students/me': ME_SIGNED_IN,
    'GET /api/conversations': { status: 200, body: { conversations: [CONVERSATION], total: 3 } },
    'GET /api/learning-sessions': {
      status: 200,
      body: {
        sessions: [
          {
            id: 's1',
            grade: 12,
            subject: 'biology',
            started_at: '2026-11-20T02:00:00Z',
            ended_at: '2026-11-20T02:20:00Z',
            questions_asked: 1,
          },
        ],
      },
    },
    'GET /api/conversations/c1': {
      status: 200,
      body: {
        ...CONVERSATION,
        messages: [
          {
            id: 'm1',
            role: 'user',
            content: 'အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ။',
            spoken: false,
            grounded: null,
            sources: [],
            created_at: '2026-11-20T02:00:00Z',
          },
          {
            id: 'm2',
            role: 'assistant',
            content: 'အပင်များ အစာ ထုတ်လုပ်ခြင်း ဖြစ်ပါသည်။',
            spoken: false,
            grounded: true,
            sources: [],
            created_at: '2026-11-20T02:00:05Z',
          },
        ],
      },
    },
  })
}

beforeEach(() => {
  window.sessionStorage.clear()
  window.localStorage.clear()
  FakeWebSocket.instances = []
  vi.stubGlobal('WebSocket', FakeWebSocket)
})

describe('axe audit: control', () => {
  it('really catches problems (an unlabelled field and an empty button)', async () => {
    const { container } = render(
      <main>
        {/* Deliberately broken markup: the audit must report it. */}
        {/* oxlint-disable-next-line jsx-a11y/control-has-associated-label */}
        <input type="text" />
        {/* oxlint-disable-next-line jsx-a11y/control-has-associated-label */}
        <button type="button" />
      </main>,
    )
    await expect(expectNoAxeViolations(container)).rejects.toThrow(/label|button-name/)
  })
})

describe('axe audit: guest pages', () => {
  beforeEach(() => {
    installFakeServer({
      'GET /api/students/me': ME_GUEST,
      'POST /api/auth/register': error(409, 'username_taken'),
      'POST /api/auth/login': error(401, 'invalid_credentials'),
    })
  })

  it.each(['/', '/register', '/login', '/settings', '/history', '/nowhere'])('%s', async (path) => {
    renderAt(path)
    await screen.findAllByRole('link', { name: t('nav.signIn') })
    await expectNoAxeViolations()
  })

  it('learning page, connected, with a conversation', async () => {
    window.sessionStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        id: 'x',
        messages: [
          { id: 'q', role: 'user', content: 'ရေ ဆိုတာ ဘာလဲ။' },
          { id: 'a', role: 'assistant', content: 'ရေသည် အရည် ဖြစ်ပါသည်။', grounded: false },
        ],
      }),
    )
    renderAt('/learn')
    const ws = FakeWebSocket.last()
    act(() => ws.open())
    act(() => ws.receive(READY))
    await screen.findByRole('link', { name: t('nav.signIn') })
    await expectNoAxeViolations()
  })

  it('registration with an error shown', async () => {
    const user = userEvent.setup()
    renderAt('/register')
    await user.type(screen.getByLabelText(t('account.username')), 'aung_aung')
    await user.type(screen.getByLabelText(t('account.password')), 'rain falls in june')
    await user.click(screen.getByRole('button', { name: t('account.register') }))
    await screen.findByText(t('account.errors.username_taken'))
    await expectNoAxeViolations()
  })

  it('sign-in with an error shown', async () => {
    const user = userEvent.setup()
    renderAt('/login')
    await user.type(screen.getByLabelText(t('account.username')), 'aung_aung')
    await user.type(screen.getByLabelText(t('account.password')), 'wrong one')
    await user.click(screen.getByRole('button', { name: t('account.signIn') }))
    await screen.findByText(t('account.errors.invalid_credentials'))
    await expectNoAxeViolations()
  })
})

describe('axe audit: signed-in pages', () => {
  beforeEach(() => {
    signedInServer()
  })

  it('settings', async () => {
    renderAt('/settings')
    await screen.findByLabelText(t('settings.defaultSubject'))
    await expectNoAxeViolations()
  })

  it('settings with a delete confirmation open', async () => {
    const user = userEvent.setup()
    renderAt('/settings')
    await user.click(await screen.findByRole('button', { name: t('settings.deleteHistory') }))
    await expectNoAxeViolations()
  })

  it('history list', async () => {
    renderAt('/history')
    await screen.findByRole('button', { name: t('history.showMore') })
    await expectNoAxeViolations()
  })

  it('saved conversation', async () => {
    renderAt('/history/c1')
    await screen.findByTestId('conversation')
    await expectNoAxeViolations()
  })

  it('learning page with the saving note', async () => {
    renderAt('/learn')
    const ws = FakeWebSocket.last()
    act(() => ws.open())
    act(() => ws.receive({ ...READY, signed_in: true, saving: true, conversation_id: null }))
    await screen.findByTestId('saving-note')
    await expectNoAxeViolations()
  })
})
