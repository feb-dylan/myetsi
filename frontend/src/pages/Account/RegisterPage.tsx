import { useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { announce } from '../../accessibility/announcements'
import { usePageTitle } from '../../accessibility/usePageTitle'
import { displayName, useAuth } from '../../auth/authContext'
import { ShowPassword, TextField } from '../../components/Form/TextField'
import { linkClass, primaryButton } from '../../components/Form/styles'
import { PageHeading } from '../../components/PageHeading/PageHeading'
import { register } from '../../services/account'
import { describeError } from './accountErrors'

type Field = 'username' | 'displayName' | 'password' | 'form'

/**
 * Create an account: username, optional name, password. The page says what is saved and why
 * (plan 4.2) before the student submits.
 */
export function RegisterPage() {
  const { t } = useTranslation()
  usePageTitle(t('pages.register.title'))
  const auth = useAuth()
  const navigate = useNavigate()

  const [username, setUsername] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ field: Field; message: string } | null>(null)
  const usernameRef = useRef<HTMLInputElement>(null)
  const displayNameRef = useRef<HTMLInputElement>(null)
  const passwordRef = useRef<HTMLInputElement>(null)
  const formRef = useRef<HTMLParagraphElement>(null)
  const refFor = (field: Field) =>
    ({ username: usernameRef, displayName: displayNameRef, password: passwordRef, form: formRef })[
      field
    ]

  function fail(field: Field, message: string) {
    setError({ field, message })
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
      await register({ username, password, ...(name.trim() ? { display_name: name } : {}) })
      const student = await auth.refresh()
      if (student) announce(t('account.welcome', { name: displayName(student) }))
      void navigate('/learn')
    } catch (err) {
      const { message, field } = describeError(t, err)
      fail(field === 'currentPassword' ? 'form' : field, message)
    } finally {
      setBusy(false)
    }
  }

  const fieldError = (field: Field) => (error?.field === field ? error.message : null)

  if (auth.status === 'signedIn' && auth.student) {
    return (
      <>
        <PageHeading>{t('pages.register.title')}</PageHeading>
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
      <PageHeading>{t('pages.register.title')}</PageHeading>

      <section
        aria-labelledby="privacy-title"
        className="mt-6 rounded-lg border-2 border-gray-300 p-4"
      >
        <h2 id="privacy-title" className="text-xl font-bold">
          {t('account.privacyTitle')}
        </h2>
        <p className="mt-2 text-lg">{t('account.privacy')}</p>
      </section>

      <form onSubmit={onSubmit} noValidate className="mt-6 space-y-6">
        <p
          ref={formRef}
          tabIndex={-1}
          className={error?.field === 'form' ? 'text-lg font-bold text-red-800' : 'sr-only'}
        >
          {error?.field === 'form' ? error.message : ''}
        </p>
        <TextField
          ref={usernameRef}
          id="register-username"
          label={t('account.username')}
          hint={t('account.usernameHint')}
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          maxLength={32}
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          error={fieldError('username')}
        />
        <TextField
          ref={displayNameRef}
          id="register-name"
          label={t('account.displayName')}
          hint={t('account.displayNameHint')}
          lang="my"
          autoComplete="nickname"
          maxLength={100}
          value={name}
          onChange={(event) => setName(event.target.value)}
          error={fieldError('displayName')}
        />
        <div className="space-y-3">
          <TextField
            ref={passwordRef}
            id="register-password"
            label={t('account.password')}
            hint={t('account.passwordHint')}
            type={showPassword ? 'text' : 'password'}
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            error={fieldError('password')}
          />
          <ShowPassword
            id="register-show-password"
            checked={showPassword}
            onChange={setShowPassword}
            label={t('account.showPassword')}
          />
        </div>
        <button type="submit" aria-disabled={busy} aria-busy={busy} className={primaryButton}>
          {busy ? t('account.registering') : t('account.register')}
        </button>
      </form>
      <p className="mt-8 text-lg">
        {t('account.haveAccount')}{' '}
        <Link to="/login" className={linkClass}>
          {t('account.signInInstead')}
        </Link>
      </p>
    </>
  )
}
