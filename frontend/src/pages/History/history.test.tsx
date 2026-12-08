import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import App from '../../App'
import i18n from '../../i18n'
import type { ConversationDetail, ConversationSummary } from '../../services/account'
import { loadConversation, STORAGE_KEY } from '../../services/conversationStore'
import { error, installFakeServer, ME_GUEST, ME_SIGNED_IN } from '../../test/fakeServer'
import { FakeWebSocket, READY } from '../../test/fakeWebSocket'

vi.mock('../../accessibility/earcons', () => ({ playEarcon: vi.fn(() => Promise.resolve()) }))

const t = (key: string, params: Record<string, unknown> = {}) => i18n.t(key, params)

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

function summary(n: number, extra: Partial<ConversationSummary> = {}): ConversationSummary {
  return {
    id: `c${n}`,
    title: `အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ${n}`,
    subject: 'biology',
    created_at: '2026-11-20T02:00:00Z',
    updated_at: '2026-11-20T02:30:00Z',
    question_count: 2,
    ...extra,
  }
}

const DETAIL: ConversationDetail = {
  ...summary(1),
  messages: [
    {
      id: 'm1',
      role: 'user',
      content: 'အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ။',
      spoken: true,
      grounded: null,
      sources: [],
      created_at: '2026-11-20T02:00:00Z',
    },
    {
      id: 'm2',
      role: 'assistant',
      content: 'အပင်များက နေရောင်ခြည်ဖြင့် အစာ ထုတ်လုပ်ခြင်း ဖြစ်ပါသည်။',
      spoken: false,
      grounded: true,
      sources: [{ textbook: 'ဇီဝဗေဒ', chapter: 'အခန်း ၂', page: 3 }],
      created_at: '2026-11-20T02:00:05Z',
    },
  ],
}

beforeEach(() => {
  window.sessionStorage.clear()
  window.localStorage.clear()
  FakeWebSocket.instances = []
  vi.stubGlobal('WebSocket', FakeWebSocket)
})

describe('History page', () => {
  it('asks guests to sign in', async () => {
    installFakeServer({ 'GET /api/students/me': ME_GUEST })
    renderAt('/history')
    expect(await screen.findByText(t('account.signInRequired'))).toBeInTheDocument()
  })

  it('lists saved conversations as links with a description, and study sessions', async () => {
    installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'GET /api/conversations': {
        status: 200,
        body: { conversations: [summary(1), summary(2, { subject: null })], total: 2 },
      },
      'GET /api/learning-sessions': {
        status: 200,
        body: {
          sessions: [
            {
              id: 's1',
              grade: 12,
              subject: 'biology',
              started_at: '2026-11-20T02:00:00Z',
              ended_at: '2026-11-20T02:25:00Z',
              questions_asked: 3,
            },
          ],
        },
      },
      'GET /api/progress': {
        status: 200,
        body: {
          saving: true,
          books: [],
          quiz_attempts: [
            {
              id: 'qa1',
              book_id: 'b1',
              book_title: 'ဇီဝဗေဒ ဖတ်စာအုပ်',
              subject: 'biology',
              language: 'my',
              chapter: null,
              current_index: 5,
              score: 4,
              total: 5,
              started_at: '2026-11-20T02:00:00Z',
              finished_at: '2026-11-20T02:10:00Z',
              updated_at: '2026-11-20T02:10:00Z',
            },
          ],
        },
      },
    })
    renderAt('/history')
    const list = await screen.findByRole('region', { name: t('history.conversationsTitle') })
    const link = within(list).getByRole('link', { name: 'အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း 1' })
    expect(link).toHaveAttribute('href', '/history/c1')
    expect(link).toHaveAccessibleDescription(expect.stringContaining('ဇီဝဗေဒ'))
    expect(link).toHaveAccessibleDescription(expect.stringContaining('2'))
    expect(within(list).getByText(new RegExp(t('history.noSubject')))).toBeInTheDocument()
    const sessions = screen.getByRole('region', { name: t('history.sessionsTitle') })
    expect(within(sessions).getAllByRole('listitem')).toHaveLength(1)
    expect(within(sessions).getByRole('listitem')).toHaveTextContent('25')
    const scores = screen.getByRole('region', { name: t('history.scoresTitle') })
    expect(within(scores).getByText(/ဇီဝဗေဒ ဖတ်စာအုပ်.*5 ခုအနက် 4 ခု/)).toBeInTheDocument()
    // No "show more" when everything is shown.
    expect(screen.queryByRole('button', { name: t('history.showMore') })).toBeNull()
  })

  it('shows the empty state', async () => {
    installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'GET /api/conversations': { status: 200, body: { conversations: [], total: 0 } },
      'GET /api/learning-sessions': { status: 200, body: { sessions: [] } },
    })
    renderAt('/history')
    expect(await screen.findByText(t('history.empty'))).toBeInTheDocument()
    expect(screen.getByText(t('history.sessionsEmpty'))).toBeInTheDocument()
  })

  it('loads more and moves focus to the first new conversation', async () => {
    const server = installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'GET /api/conversations': (_body, url) => ({
        status: 200,
        body: url.includes('offset=0')
          ? { conversations: [summary(1)], total: 2 }
          : { conversations: [summary(2)], total: 2 },
      }),
      'GET /api/learning-sessions': { status: 200, body: { sessions: [] } },
    })
    const user = userEvent.setup()
    renderAt('/history')
    await user.click(await screen.findByRole('button', { name: t('history.showMore') }))
    const second = await screen.findByRole('link', { name: 'အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း 2' })
    await waitFor(() => expect(second).toHaveFocus())
    expect(server.callsTo('GET /api/conversations')[1].url).toContain('offset=1')
  })

  it('offers to try again when loading fails', async () => {
    let fail = true
    installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'GET /api/conversations': () =>
        fail ? error(500, 'server') : { status: 200, body: { conversations: [], total: 0 } },
      'GET /api/learning-sessions': { status: 200, body: { sessions: [] } },
    })
    const user = userEvent.setup()
    renderAt('/history')
    const retry = await screen.findByRole('button', { name: t('history.retry') })
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent(t('history.loadFailed')),
    )
    fail = false
    await user.click(retry)
    expect(await screen.findByText(t('history.empty'))).toBeInTheDocument()
  })
})

describe('Saved conversation page', () => {
  function server(extra = {}) {
    return installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'GET /api/conversations/c1': { status: 200, body: DETAIL },
      ...extra,
    })
  }

  it('shows the questions and answers again', async () => {
    server()
    renderAt('/history/c1')
    const conversation = await screen.findByTestId('conversation')
    const items = within(conversation).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(items[0]).toHaveTextContent('အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ။')
    expect(items[1]).toHaveTextContent(t('tutor.fromTextbook'))
  })

  it('continues the conversation on the learning page with the same saved id', async () => {
    server()
    const user = userEvent.setup()
    renderAt('/history/c1')
    await user.click(await screen.findByRole('button', { name: t('history.continue') }))

    expect(
      await screen.findByRole('heading', { level: 1, name: t('pages.learning.title') }),
    ).toHaveFocus()
    expect(loadConversation().serverId).toBe('c1')
    expect(window.localStorage.getItem('myetsi.subject')).toBe('biology')
    const ws = FakeWebSocket.last()
    act(() => ws.open())
    const start = ws.messages()[0]
    expect(start.conversation_id).toBe('c1')
    expect(start.subject).toBe('biology')
    expect(start.history).toEqual([
      { role: 'user', content: DETAIL.messages[0].content },
      { role: 'assistant', content: DETAIL.messages[1].content },
    ])
    // The earlier questions are on screen.
    expect(within(screen.getByTestId('conversation')).getAllByRole('listitem')).toHaveLength(2)
  })

  it('deletes after confirmation and goes back to the history list', async () => {
    const api = server({
      'DELETE /api/conversations/c1': { status: 204 },
      'GET /api/conversations': { status: 200, body: { conversations: [], total: 0 } },
      'GET /api/learning-sessions': { status: 200, body: { sessions: [] } },
    })
    const user = userEvent.setup()
    renderAt('/history/c1')
    await user.click(await screen.findByRole('button', { name: t('history.delete') }))
    expect(screen.getByText(t('history.deleteConfirm'))).toHaveFocus()
    await user.click(screen.getByRole('button', { name: t('settings.confirmYes') }))
    await waitFor(() =>
      expect(
        screen.getByRole('heading', { level: 1, name: t('pages.history.title') }),
      ).toHaveFocus(),
    )
    expect(api.callsTo('DELETE /api/conversations/c1')).toHaveLength(1)
  })

  it('says when a conversation does not exist (or is someone else’s)', async () => {
    installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'GET /api/conversations/zzz': error(404, 'conversation_not_found'),
    })
    renderAt('/history/zzz')
    expect(await screen.findByText(t('account.errors.conversation_not_found'))).toBeInTheDocument()
    expect(screen.getByRole('link', { name: t('history.backToHistory') })).toBeInTheDocument()
  })
})

describe('Learning page and saved history', () => {
  function connect(ready: object) {
    renderAt('/learn')
    const ws = FakeWebSocket.last()
    act(() => ws.open())
    act(() => ws.receive(ready))
    return ws
  }

  it('tells a signed-in student that the conversation is saved', () => {
    connect({ ...READY, signed_in: true, saving: true, conversation_id: null })
    const note = screen.getByTestId('saving-note')
    expect(note).toHaveTextContent(t('account.savingNote'))
    expect(within(note).getByRole('link', { name: t('account.goToHistory') })).toHaveAttribute(
      'href',
      '/history',
    )
  })

  it('tells guests their conversation is not saved', () => {
    connect(READY)
    expect(screen.getByTestId('saving-note')).toHaveTextContent(t('account.guestNote'))
  })

  it('tells a student with saving turned off', () => {
    connect({ ...READY, signed_in: true, saving: false, conversation_id: null })
    expect(screen.getByTestId('saving-note')).toHaveTextContent(t('account.notSavingNote'))
  })

  it('remembers the saved conversation id and sends it again after a reconnect', () => {
    // A question was just answered (an empty conversation is never stored).
    window.sessionStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        id: 'local',
        messages: [
          { id: 'q', role: 'user', content: 'q' },
          { id: 'a', role: 'assistant', content: 'a' },
        ],
      }),
    )
    vi.useFakeTimers()
    try {
      const ws = connect({ ...READY, signed_in: true, saving: true, conversation_id: null })
      act(() => {
        ws.receive({ type: 'status', turn: 1, stage: 'thinking' })
        ws.receive({ type: 'saved', turn: 1, conversation_id: 'srv-1' })
      })
      expect(loadConversation().serverId).toBe('srv-1')

      act(() => ws.drop())
      act(() => vi.advanceTimersByTime(1500))
      const again = FakeWebSocket.last()
      expect(again).not.toBe(ws)
      act(() => again.open())
      expect(again.messages()[0].conversation_id).toBe('srv-1')
    } finally {
      vi.useRealTimers()
    }
  })

  it('forgets a saved id the server no longer accepts', () => {
    window.sessionStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({ id: 'local', messages: [], serverId: 'deleted-one' }),
    )
    connect({ ...READY, signed_in: true, saving: true, conversation_id: null })
    expect(loadConversation().serverId).toBeUndefined()
  })
})
