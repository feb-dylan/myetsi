import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { soundCuesEnabled, setSoundCuesEnabled } from '../../accessibility/soundCues'
import App from '../../App'
import i18n from '../../i18n'
import { STORAGE_KEY } from '../../services/conversationStore'
import { SUBJECT_STORAGE_KEY } from '../../services/preferences'
import {
  error,
  installFakeServer,
  ME_GUEST,
  ME_SIGNED_IN,
  STUDENT,
  type Reply,
} from '../../test/fakeServer'
import { FakeWebSocket } from '../../test/fakeWebSocket'

vi.mock('../../accessibility/earcons', () => ({ playEarcon: vi.fn(() => Promise.resolve()) }))

const t = (key: string, params: Record<string, unknown> = {}) => i18n.t(key, params)

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

const nav = () => screen.getByRole('navigation', { name: t('nav.label') })
const learningHeading = () =>
  screen.findByRole('heading', { level: 1, name: t('pages.learning.title') })

beforeEach(() => {
  window.sessionStorage.clear()
  window.localStorage.clear()
  FakeWebSocket.instances = []
  vi.stubGlobal('WebSocket', FakeWebSocket)
  setSoundCuesEnabled(true)
})

afterEach(async () => {
  await i18n.changeLanguage('my')
})

describe('Header account links', () => {
  it('shows sign-in and create-account links to guests', async () => {
    installFakeServer({ 'GET /api/students/me': ME_GUEST })
    renderAt('/')
    expect(await within(nav()).findByRole('link', { name: t('nav.signIn') })).toHaveAttribute(
      'href',
      '/login',
    )
    expect(within(nav()).getByRole('link', { name: t('nav.register') })).toBeInTheDocument()
    expect(within(nav()).queryByRole('link', { name: t('nav.history') })).toBeNull()
  })

  it('shows history, settings and sign out to a signed-in student', async () => {
    installFakeServer({ 'GET /api/students/me': ME_SIGNED_IN })
    renderAt('/')
    expect(await within(nav()).findByRole('link', { name: t('nav.history') })).toBeInTheDocument()
    expect(within(nav()).getByRole('link', { name: t('nav.settings') })).toBeInTheDocument()
    expect(within(nav()).getByRole('button', { name: t('nav.signOut') })).toBeInTheDocument()
    expect(within(nav()).queryByRole('link', { name: t('nav.signIn') })).toBeNull()
  })

  it('applies the profile: usual subject and sound cues', async () => {
    installFakeServer({
      'GET /api/students/me': {
        status: 200,
        body: { ...STUDENT, profile: { ...STUDENT.profile, sound_cues: false } },
      },
    })
    renderAt('/')
    await within(nav()).findByRole('link', { name: t('nav.history') })
    expect(window.localStorage.getItem(SUBJECT_STORAGE_KEY)).toBe('biology')
    expect(soundCuesEnabled()).toBe(false)
  })

  it('signs out: tells the server, forgets the conversation, shows guest links', async () => {
    const server = installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'POST /api/auth/logout': { status: 204 },
    })
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ id: 'c', messages: [] }))
    const user = userEvent.setup()
    renderAt('/')
    await user.click(await within(nav()).findByRole('button', { name: t('nav.signOut') }))
    expect(await within(nav()).findByRole('link', { name: t('nav.signIn') })).toBeInTheDocument()
    expect(server.callsTo('POST /api/auth/logout')).toHaveLength(1)
    expect(window.sessionStorage.getItem(STORAGE_KEY)).toBeNull()
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent(t('account.signedOut')),
    )
  })

  it('works as a guest when the server cannot be reached', async () => {
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('Failed to fetch')))
    renderAt('/')
    expect(await within(nav()).findByRole('link', { name: t('nav.signIn') })).toBeInTheDocument()
  })
})

describe('Create account', () => {
  async function fillAndSubmit(fields: { username?: string; name?: string; password?: string }) {
    const user = userEvent.setup()
    if (fields.username) {
      await user.type(screen.getByLabelText(t('account.username')), fields.username)
    }
    if (fields.name) await user.type(screen.getByLabelText(t('account.displayName')), fields.name)
    if (fields.password) {
      await user.type(screen.getByLabelText(t('account.password')), fields.password)
    }
    await user.click(screen.getByRole('button', { name: t('account.register') }))
    return user
  }

  it('explains what is saved before signing up', async () => {
    installFakeServer({ 'GET /api/students/me': ME_GUEST })
    renderAt('/register')
    const privacy = await screen.findByRole('region', { name: t('account.privacyTitle') })
    expect(privacy).toHaveTextContent(t('account.privacy'))
  })

  it('creates the account, signs in and goes to the learning page', async () => {
    let signedIn = false
    const server = installFakeServer({
      'GET /api/students/me': () => (signedIn ? (ME_SIGNED_IN as Reply) : (ME_GUEST as Reply)),
      'POST /api/auth/register': () => {
        signedIn = true
        return { status: 201, body: { user: STUDENT.user } }
      },
    })
    renderAt('/register')
    await fillAndSubmit({ username: 'aung_aung', name: 'မောင်အောင်', password: 'rain falls in june' })

    expect(await learningHeading()).toHaveFocus()
    expect(server.callsTo('POST /api/auth/register')[0].body).toEqual({
      username: 'aung_aung',
      password: 'rain falls in june',
      display_name: 'မောင်အောင်',
    })
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent(
        t('account.welcome', { name: 'မောင်အောင်' }),
      ),
    )
  })

  it('puts focus on the field with the problem and reads the error with it', async () => {
    installFakeServer({
      'GET /api/students/me': ME_GUEST,
      'POST /api/auth/register': error(409, 'username_taken'),
    })
    renderAt('/register')
    await fillAndSubmit({ username: 'aung_aung', password: 'rain falls in june' })

    const username = screen.getByLabelText(t('account.username'))
    await waitFor(() => expect(username).toHaveFocus())
    expect(username).toHaveAttribute('aria-invalid', 'true')
    expect(username).toHaveAccessibleDescription(
      expect.stringContaining(t('account.errors.username_taken')),
    )
  })

  it('maps password problems to the password field', async () => {
    installFakeServer({
      'GET /api/students/me': ME_GUEST,
      'POST /api/auth/register': error(422, 'password_too_common'),
    })
    renderAt('/register')
    await fillAndSubmit({ username: 'aung_aung', password: '12345678' })
    const password = screen.getByLabelText(t('account.password'))
    await waitFor(() => expect(password).toHaveFocus())
    expect(password).toHaveAccessibleDescription(
      expect.stringContaining(t('account.errors.password_too_common')),
    )
  })

  it('checks empty fields before sending anything', async () => {
    const server = installFakeServer({ 'GET /api/students/me': ME_GUEST })
    renderAt('/register')
    await fillAndSubmit({})
    const username = screen.getByLabelText(t('account.username'))
    await waitFor(() => expect(username).toHaveFocus())
    expect(username).toHaveAccessibleDescription(
      expect.stringContaining(t('account.errors.required')),
    )
    expect(server.callsTo('POST /api/auth/register')).toHaveLength(0)
  })

  it('can show the password while typing', async () => {
    installFakeServer({ 'GET /api/students/me': ME_GUEST })
    const user = userEvent.setup()
    renderAt('/register')
    const password = screen.getByLabelText(t('account.password'))
    expect(password).toHaveAttribute('type', 'password')
    await user.click(screen.getByLabelText(t('account.showPassword')))
    expect(password).toHaveAttribute('type', 'text')
  })
})

describe('Sign in', () => {
  it('signs in and goes to the learning page', async () => {
    let signedIn = false
    const server = installFakeServer({
      'GET /api/students/me': () => (signedIn ? (ME_SIGNED_IN as Reply) : (ME_GUEST as Reply)),
      'POST /api/auth/login': () => {
        signedIn = true
        return { status: 200, body: { user: STUDENT.user } }
      },
    })
    const user = userEvent.setup()
    renderAt('/login')
    await user.type(screen.getByLabelText(t('account.username')), 'aung_aung')
    await user.type(screen.getByLabelText(t('account.password')), 'rain falls in june')
    await user.keyboard('{Enter}')
    expect(await learningHeading()).toHaveFocus()
    expect(server.callsTo('POST /api/auth/login')[0].body).toEqual({
      username: 'aung_aung',
      password: 'rain falls in june',
    })
  })

  it('moves focus to the message when the username or password is wrong', async () => {
    installFakeServer({
      'GET /api/students/me': ME_GUEST,
      'POST /api/auth/login': error(401, 'invalid_credentials'),
    })
    const user = userEvent.setup()
    renderAt('/login')
    await user.type(screen.getByLabelText(t('account.username')), 'aung_aung')
    await user.type(screen.getByLabelText(t('account.password')), 'wrong password')
    await user.click(screen.getByRole('button', { name: t('account.signIn') }))
    const message = await screen.findByText(t('account.errors.invalid_credentials'))
    await waitFor(() => expect(message).toHaveFocus())
  })

  it('says how long to wait after too many attempts', async () => {
    installFakeServer({
      'GET /api/students/me': ME_GUEST,
      'POST /api/auth/login': error(429, 'rate_limited', { 'Retry-After': '120' }),
    })
    const user = userEvent.setup()
    renderAt('/login')
    await user.type(screen.getByLabelText(t('account.username')), 'aung_aung')
    await user.type(screen.getByLabelText(t('account.password')), 'whatever it is')
    await user.click(screen.getByRole('button', { name: t('account.signIn') }))
    expect(
      await screen.findByText(t('account.errors.rate_limited_wait', { seconds: 120 })),
    ).toBeInTheDocument()
  })
})

describe('Settings', () => {
  it('asks guests to sign in', async () => {
    installFakeServer({ 'GET /api/students/me': ME_GUEST })
    renderAt('/settings')
    expect(await screen.findByText(t('account.signInRequired'))).toBeInTheDocument()
  })

  it('shows the profile and saves only after Save is pressed', async () => {
    const server = installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'PUT /api/students/me': (body) => ({
        status: 200,
        body: { user: STUDENT.user, profile: { ...STUDENT.profile, ...(body as object) } },
      }),
    })
    const user = userEvent.setup()
    renderAt('/settings')
    const subject = await screen.findByLabelText(t('settings.defaultSubject'))
    expect(subject).toHaveValue('biology')
    expect(screen.getByLabelText(t('settings.saveHistory'))).toBeChecked()

    await user.selectOptions(subject, 'physics')
    await user.click(screen.getByLabelText(t('settings.soundCues')))
    await user.click(screen.getByLabelText(t('settings.saveHistory')))
    expect(server.callsTo('PUT /api/students/me')).toHaveLength(0)
    await user.click(screen.getByRole('button', { name: t('settings.save') }))

    await waitFor(() => expect(server.callsTo('PUT /api/students/me')).toHaveLength(1))
    expect(server.callsTo('PUT /api/students/me')[0].body).toEqual({
      display_name: 'မောင်အောင်',
      grade: 12,
      default_subject: 'physics',
      preferred_language: 'my',
      speak_answers: true,
      sound_cues: false,
      save_history: false,
    })
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(t('settings.saved')))
    expect(soundCuesEnabled()).toBe(false)
  })

  it('switches the website language when saved', async () => {
    installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'PUT /api/students/me': (body) => ({
        status: 200,
        body: { user: STUDENT.user, profile: { ...STUDENT.profile, ...(body as object) } },
      }),
    })
    const user = userEvent.setup()
    renderAt('/settings')
    await user.selectOptions(await screen.findByLabelText(t('settings.language')), 'en')
    await user.click(screen.getByRole('button', { name: t('settings.save') }))
    expect(await screen.findByRole('button', { name: 'Save settings' })).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('en')
  })

  it('changes the password and reports a wrong current password on that field', async () => {
    let attempts = 0
    const server = installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'PUT /api/students/me/password': () =>
        ++attempts === 1 ? error(403, 'wrong_password') : { status: 204 },
    })
    const user = userEvent.setup()
    renderAt('/settings')
    const current = await screen.findByLabelText(t('settings.currentPassword'))
    const next = screen.getByLabelText(t('settings.newPassword'))
    await user.type(current, 'not my password')
    await user.type(next, 'monsoon season')
    await user.click(screen.getByRole('button', { name: t('settings.changePassword') }))
    await waitFor(() => expect(current).toHaveFocus())
    expect(current).toHaveAccessibleDescription(
      expect.stringContaining(t('account.errors.wrong_password')),
    )

    await user.clear(current)
    await user.type(current, 'rain falls in june')
    await user.click(screen.getByRole('button', { name: t('settings.changePassword') }))
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent(t('settings.passwordChanged')),
    )
    expect(server.callsTo('PUT /api/students/me/password')[1].body).toEqual({
      current_password: 'rain falls in june',
      new_password: 'monsoon season',
    })
    expect(current).toHaveValue('')
  })

  it('confirms before deleting all history; cancel puts focus back', async () => {
    const server = installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'DELETE /api/students/me/history': { status: 204 },
    })
    const user = userEvent.setup()
    renderAt('/settings')
    const trigger = await screen.findByRole('button', { name: t('settings.deleteHistory') })
    await user.click(trigger)
    expect(screen.getByText(t('settings.deleteHistoryConfirm'))).toHaveFocus()
    await user.click(screen.getByRole('button', { name: t('settings.cancel') }))
    expect(screen.getByRole('button', { name: t('settings.deleteHistory') })).toHaveFocus()
    expect(server.callsTo('DELETE /api/students/me/history')).toHaveLength(0)

    await user.click(screen.getByRole('button', { name: t('settings.deleteHistory') }))
    await user.click(screen.getByRole('button', { name: t('settings.confirmYes') }))
    await waitFor(() => expect(server.callsTo('DELETE /api/students/me/history')).toHaveLength(1))
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent(t('settings.historyDeleted')),
    )
  })

  it('deletes the account with the password and returns home as a guest', async () => {
    const server = installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'DELETE /api/students/me': { status: 204 },
    })
    const user = userEvent.setup()
    renderAt('/settings')
    const section = await screen.findByRole('region', { name: t('settings.deleteTitle') })
    await user.type(within(section).getByLabelText(t('account.password')), 'rain falls in june')
    await user.click(within(section).getByRole('button', { name: t('settings.deleteAccount') }))
    await user.click(within(section).getByRole('button', { name: t('settings.confirmYes') }))

    expect(
      await screen.findByRole('heading', { level: 1, name: t('app.name') }),
    ).toBeInTheDocument()
    expect(server.callsTo('DELETE /api/students/me')[0].body).toEqual({
      password: 'rain falls in june',
    })
    expect(within(nav()).getByRole('link', { name: t('nav.signIn') })).toBeInTheDocument()
  })
})
