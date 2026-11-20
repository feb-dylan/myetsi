import { useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { announce } from '../../accessibility/announcements'
import { usePageTitle } from '../../accessibility/usePageTitle'
import { displayName, useAuth } from '../../auth/authContext'
import { ShowPassword, TextField } from '../../components/Form/TextField'
import { linkClass, primaryButton } from '../../components/Form/styles'
import { PageHeading } from '../../components/PageHeading/PageHeading'
import { login } from '../../services/account'
import { describeError } from './accountErrors'

type Field = 'username' | 'password' | 'form'

/**
 * Sign in with username and password. On an error, focus moves to the field concerned (or
 * to the message, for a wrong username/password) so the screen reader reads what is wrong.
 */
export function LoginPage() {
  const { t } = useTranslation()
  usePageTitle(t('pages.login.title'))
  const auth = useAuth()
  const navigate = useNavigate()

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ field: Field; message: string } | null>(null)
  const usernameRef = useRef<HTMLInputElement>(null)
  const passwordRef = useRef<HTMLInputElement>(null)
  const formRef = useRef<HTMLParagraphElement>(null)
  const refFor = (field: Field) =>
    ({ username: usernameRef, password: passwordRef, form: formRef })[field]

  function fail(field: Field, message: string) {
    setError({ field, message })
    // The element exists already (the message paragraph is always rendered).
    window.setTimeout(() => refFor(field).current?.focus(), 0)
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    if (!username.trim()) return fail('username', t('account.errors.required'))
    if (!password) return fail('password', t('account.errors.required'))
    setBusy(true)
    setError(null)
    try {
      await login({ username, password })
      const student = await auth.refresh()
      if (student) announce(t('account.welcome', { name: displayName(student) }))
      void navigate('/learn')
    } catch (err) {
      const { message } = describeError(t, err)
      fail('form', message)
    } finally {
      setBusy(false)
    }
  }

  if (auth.status === 'signedIn' && auth.student) {
    return (
      <>
        <PageHeading>{t('pages.login.title')}</PageHeading>
        <p className="mt-4 text-lg">
          {t('account.alreadySignedIn', { name: displayName(auth.student) })}
        </p>
        <Link to="/learn" className={`${linkClass} mt-4`}>
          {t('home.start')}
        </Link>
      </>
    )
  }

  return (
    <>
      <PageHeading>{t('pages.login.title')}</PageHeading>
      <form onSubmit={onSubmit} noValidate className="mt-6 space-y-6">
        <p
          ref={formRef}
          tabIndex={-1}
          id="login-error"
          className={error?.field === 'form' ? 'text-lg font-bold text-red-800' : 'sr-only'}
        >
          {error?.field === 'form' ? error.message : ''}
        </p>
        <TextField
          ref={usernameRef}
          id="login-username"
          label={t('account.username')}
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          error={error?.field === 'username' ? error.message : null}
        />
        <div className="space-y-3">
          <TextField
            ref={passwordRef}
            id="login-password"
            label={t('account.password')}
            type={showPassword ? 'text' : 'password'}
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            error={error?.field === 'password' ? error.message : null}
          />
          <ShowPassword
            id="login-show-password"
            checked={showPassword}
            onChange={setShowPassword}
            label={t('account.showPassword')}
          />
        </div>
        <button type="submit" aria-disabled={busy} aria-busy={busy} className={primaryButton}>
          {busy ? t('account.signingIn') : t('account.signIn')}
        </button>
      </form>
      <p className="mt-8 text-lg">
        {t('account.noAccount')}{' '}
        <Link to="/register" className={linkClass}>
          {t('account.createOne')}
        </Link>
      </p>
    </>
  )
}
