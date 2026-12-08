import { useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { announce } from '../../accessibility/announcements'
import { usePageTitle } from '../../accessibility/usePageTitle'
import { useAuth } from '../../auth/authContext'
import { AccountLoading, SignInRequired } from '../../components/Auth/SignInRequired'
import { ConfirmButton } from '../../components/Form/ConfirmButton'
import { ShowPassword, TextField } from '../../components/Form/TextField'
import { inputClass, primaryButton } from '../../components/Form/styles'
import { PageHeading } from '../../components/PageHeading/PageHeading'
import i18n from '../../i18n'
import {
  changePassword,
  deleteAccount,
  deleteAllHistory,
  updateProfile,
  type Language,
  type Student,
} from '../../services/account'
import { SUPPORTED_GRADES, VISIBLE_SUBJECT_IDS, type SubjectId } from '../../services/api'
import { clearConversation } from '../../services/conversationStore'
import { describeError, errorCode } from './accountErrors'

const LANGUAGES: Language[] = ['my', 'en']

const SHOW_DELETE_ACCOUNT = true

/** Settings for signed-in students: profile, accessibility, privacy, password, account. */
export function SettingsPage() {
  const { t } = useTranslation()
  usePageTitle(t('pages.settings.title'))
  const auth = useAuth()

  return (
    <>
      <PageHeading>{t('pages.settings.title')}</PageHeading>
      {auth.status === 'loading' && <AccountLoading />}
      {auth.status === 'guest' && <SignInRequired />}
      {auth.status === 'signedIn' && auth.student && (
        // Keyed by account: a different student gets fresh form state.
        <SettingsForms key={auth.student.user.id} student={auth.student} />
      )}
    </>
  )
}

function Checkbox({
  id,
  label,
  hint,
  checked,
  onChange,
}: {
  id: string
  label: string
  hint?: string
  checked: boolean
  onChange: (value: boolean) => void
}) {
  return (
    <div className="flex items-start gap-3">
      <input
        id={id}
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        aria-describedby={hint ? `${id}-hint` : undefined}
        className="mt-1 h-6 w-6 shrink-0"
      />
      <div>
        <label htmlFor={id} className="text-lg font-bold">
          {label}
        </label>
        {hint && (
          <p id={`${id}-hint`} className="text-base">
            {hint}
          </p>
        )}
      </div>
    </div>
  )
}

function SettingsForms({ student }: { student: Student }) {
  const { t } = useTranslation()
  const auth = useAuth()
  const navigate = useNavigate()
  const signedOut = () => {
    auth.forget()
    announce(t('account.errors.not_authenticated'), 'assertive')
    void navigate('/login')
  }

  // --- profile, accessibility and privacy (one form, one Save button) ---
  const { profile } = student
  const [name, setName] = useState(student.user.display_name ?? '')
  const [subject, setSubject] = useState<SubjectId | ''>(profile.default_subject ?? '')
  const [language, setLanguage] = useState<Language>(profile.preferred_language)
  const [speak, setSpeak] = useState(profile.speak_answers)
  const [soundCues, setSoundCues] = useState(profile.sound_cues)
  const [saveHistory, setSaveHistory] = useState(profile.save_history)
  const [saving, setSaving] = useState(false)
  const [profileError, setProfileError] = useState<string | null>(null)
  const [savedNote, setSavedNote] = useState('')
  const nameRef = useRef<HTMLInputElement>(null)
  const grade = profile.grade ?? SUPPORTED_GRADES[0]

  async function saveProfile(event: FormEvent) {
    event.preventDefault()
    if (saving) return
    setSaving(true)
    setProfileError(null)
    setSavedNote('')
    try {
      const updated = await updateProfile({
        display_name: name.trim() || null,
        grade,
        default_subject: subject || null,
        preferred_language: language,
        speak_answers: speak,
        sound_cues: soundCues,
        save_history: saveHistory,
      })
      auth.update(updated)
      // In the newly chosen language (the UI switches at the same time).
      const message = i18n.getFixedT(language)('settings.saved')
      setSavedNote(message)
      announce(message)
    } catch (err) {
      if (errorCode(err) === 'not_authenticated') return signedOut()
      const { message } = describeError(t, err)
      setProfileError(message)
      announce(message, 'assertive')
      if (errorCode(err) === 'invalid_display_name') nameRef.current?.focus()
    } finally {
      setSaving(false)
    }
  }

  // --- password ---
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [showPasswords, setShowPasswords] = useState(false)
  const [changing, setChanging] = useState(false)
  const [passwordError, setPasswordError] = useState<{
    field: 'current' | 'next' | 'form'
    message: string
  } | null>(null)
  const currentRef = useRef<HTMLInputElement>(null)
  const nextRef = useRef<HTMLInputElement>(null)
  const passwordFormError = useRef<HTMLParagraphElement>(null)

  async function savePassword(event: FormEvent) {
    event.preventDefault()
    if (changing) return
    const fail = (field: 'current' | 'next' | 'form', message: string) => {
      setPasswordError({ field, message })
      const target = { current: currentRef, next: nextRef, form: passwordFormError }[field]
      window.setTimeout(() => target.current?.focus(), 0)
    }
    if (!current) return fail('current', t('account.errors.required'))
    if (!next) return fail('next', t('account.errors.required'))
    setChanging(true)
    setPasswordError(null)
    try {
      await changePassword(current, next)
      setCurrent('')
      setNext('')
      announce(t('settings.passwordChanged'))
    } catch (err) {
      if (errorCode(err) === 'not_authenticated') return signedOut()
      const { message, field } = describeError(t, err)
      fail(
        field === 'currentPassword' ? 'current' : field === 'password' ? 'next' : 'form',
        message,
      )
    } finally {
      setChanging(false)
    }
  }

  // --- delete account ---
  const [deletePassword, setDeletePassword] = useState('')
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const deletePasswordRef = useRef<HTMLInputElement>(null)

  async function removeAccount() {
    if (!deletePassword) {
      setDeleteError(t('account.errors.required'))
      window.setTimeout(() => deletePasswordRef.current?.focus(), 0)
      return
    }
    try {
      await deleteAccount(deletePassword)
      auth.forget()
      announce(t('settings.accountDeleted'))
      void navigate('/')
    } catch (err) {
      if (errorCode(err) === 'not_authenticated') return signedOut()
      setDeleteError(describeError(t, err).message)
      window.setTimeout(() => deletePasswordRef.current?.focus(), 0)
    }
  }

  async function removeHistory() {
    try {
      await deleteAllHistory()
      clearConversation()
      announce(t('settings.historyDeleted'))
    } catch (err) {
      if (errorCode(err) === 'not_authenticated') return signedOut()
      announce(describeError(t, err).message, 'assertive')
    }
  }

  const confirmTexts = {
    confirmLabel: t('settings.confirmYes'),
    cancelLabel: t('settings.cancel'),
    cancelledMessage: t('settings.cancelled'),
    busyLabel: t('settings.deleting'),
  }

  return (
    <>
      <form id="settings-profile-form" onSubmit={saveProfile} noValidate className="mt-6 space-y-8">
        <section aria-labelledby="settings-profile" className="space-y-5">
          <h2 id="settings-profile" className="text-2xl font-bold">
            {t('settings.profileTitle')}
          </h2>
          <p className="text-lg">
            {t('account.username')}: <strong>{student.user.username}</strong>
          </p>
          <TextField
            ref={nameRef}
            id="settings-name"
            label={t('account.displayName')}
            hint={t('account.displayNameHint')}
            lang="my"
            maxLength={100}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <p className="text-lg">
            {t('settings.grade')}: <strong>{t('tutor.grade', { grade })}</strong>
          </p>
          <div>
            <label htmlFor="settings-subject" className="block text-lg font-bold">
              {t('settings.defaultSubject')}
            </label>
            <p id="settings-subject-hint" className="text-base">
              {t('settings.defaultSubjectHint')}
            </p>
            <select
              id="settings-subject"
              aria-describedby="settings-subject-hint"
              value={subject}
              onChange={(event) => setSubject(event.target.value as SubjectId | '')}
              className={inputClass}
            >
              <option value="">{t('settings.noDefaultSubject')}</option>
              {/* DEMO: hidden. Was SUBJECT_IDS (all six subjects). */}
              {VISIBLE_SUBJECT_IDS.map((id) => (
                <option key={id} value={id}>
                  {t(`tutor.subjects.${id}`)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="settings-language" className="block text-lg font-bold">
              {t('settings.language')}
            </label>
            <select
              id="settings-language"
              value={language}
              onChange={(event) => {
                const next = event.target.value as Language
                setLanguage(next)
                void i18n.changeLanguage(next)
              }}
              className={inputClass}
            >
              {LANGUAGES.map((code) => (
                <option key={code} value={code} lang={code}>
                  {t(`settings.languages.${code}`)}
                </option>
              ))}
            </select>
          </div>
        </section>

        <section aria-labelledby="settings-a11y" className="space-y-5">
          <h2 id="settings-a11y" className="text-2xl font-bold">
            {t('settings.accessibilityTitle')}
          </h2>
          <Checkbox
            id="settings-speak"
            label={t('settings.speakAnswers')}
            hint={t('settings.speakAnswersHint')}
            checked={speak}
            onChange={setSpeak}
          />
          <Checkbox
            id="settings-sound-cues"
            label={t('settings.soundCues')}
            checked={soundCues}
            onChange={setSoundCues}
          />
        </section>

        <section aria-labelledby="settings-privacy" className="space-y-5">
          <h2 id="settings-privacy" className="text-2xl font-bold">
            {t('settings.privacyTitle')}
          </h2>
          <Checkbox
            id="settings-save-history"
            label={t('settings.saveHistory')}
            hint={t('settings.saveHistoryHint')}
            checked={saveHistory}
            onChange={setSaveHistory}
          />
        </section>

        {profileError && <p className="text-lg font-bold text-red-800">{profileError}</p>}
        {savedNote && <p className="text-lg">{savedNote}</p>}
        <button type="submit" aria-disabled={saving} aria-busy={saving} className={primaryButton}>
          {saving ? t('settings.saving') : t('settings.save')}
        </button>
      </form>

      <section aria-labelledby="settings-delete-history" className="mt-10 space-y-3">
        <h2 id="settings-delete-history" className="text-2xl font-bold">
          {t('settings.deleteHistory')}
        </h2>
        <ConfirmButton
          label={t('settings.deleteHistory')}
          question={t('settings.deleteHistoryConfirm')}
          onConfirm={removeHistory}
          {...confirmTexts}
        />
      </section>

      <section aria-labelledby="settings-password" className="mt-10">
        <h2 id="settings-password" className="text-2xl font-bold">
          {t('settings.passwordTitle')}
        </h2>
        <form onSubmit={savePassword} noValidate className="mt-4 space-y-5">
          <p
            ref={passwordFormError}
            tabIndex={-1}
            className={
              passwordError?.field === 'form' ? 'text-lg font-bold text-red-800' : 'sr-only'
            }
          >
            {passwordError?.field === 'form' ? passwordError.message : ''}
          </p>
          <TextField
            ref={currentRef}
            id="settings-current-password"
            label={t('settings.currentPassword')}
            type={showPasswords ? 'text' : 'password'}
            autoComplete="current-password"
            value={current}
            onChange={(event) => setCurrent(event.target.value)}
            error={passwordError?.field === 'current' ? passwordError.message : null}
          />
          <TextField
            ref={nextRef}
            id="settings-new-password"
            label={t('settings.newPassword')}
            hint={t('account.passwordHint')}
            type={showPasswords ? 'text' : 'password'}
            autoComplete="new-password"
            value={next}
            onChange={(event) => setNext(event.target.value)}
            error={passwordError?.field === 'next' ? passwordError.message : null}
          />
          <ShowPassword
            id="settings-show-passwords"
            checked={showPasswords}
            onChange={setShowPasswords}
            label={t('account.showPassword')}
          />
          <button
            type="submit"
            aria-disabled={changing}
            aria-busy={changing}
            className={primaryButton}
          >
            {changing ? t('settings.changingPassword') : t('settings.changePassword')}
          </button>
        </form>
      </section>

      {/* DEMO: hidden (SHOW_DELETE_ACCOUNT). */}
      {SHOW_DELETE_ACCOUNT && (
        <section aria-labelledby="settings-delete-account" className="mt-10 space-y-4">
          <h2 id="settings-delete-account" className="text-2xl font-bold">
            {t('settings.deleteTitle')}
          </h2>
          <p className="text-lg">{t('settings.deleteIntro')}</p>
          <TextField
            ref={deletePasswordRef}
            id="settings-delete-password"
            label={t('account.password')}
            type="password"
            autoComplete="current-password"
            value={deletePassword}
            onChange={(event) => setDeletePassword(event.target.value)}
            error={deleteError}
          />
          <ConfirmButton
            label={t('settings.deleteAccount')}
            question={t('settings.deleteConfirm')}
            onConfirm={removeAccount}
            {...confirmTexts}
          />
        </section>
      )}
    </>
  )
}
