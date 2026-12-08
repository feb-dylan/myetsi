import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { announce } from '../../accessibility/announcements'
import { usePageTitle } from '../../accessibility/usePageTitle'
import { useAuth } from '../../auth/authContext'
import { AccountLoading, SignInRequired } from '../../components/Auth/SignInRequired'
import { ConfirmButton } from '../../components/Form/ConfirmButton'
import { linkClass, primaryButton } from '../../components/Form/styles'
import { PageHeading } from '../../components/PageHeading/PageHeading'
import { BrailleExport } from '../../components/Braille/BrailleExport'
import { Conversation } from '../../components/Tutor/Conversation'
import {
  deleteConversation,
  getConversation,
  type ConversationDetail,
} from '../../services/account'
import { newId, saveConversation, type ConversationMessage } from '../../services/conversationStore'
import { rememberSubject } from '../../services/preferences'
import { formatDateTime } from '../../utils/formatDate'
import { describeError, errorCode } from '../Account/accountErrors'

/** One saved conversation: read it again, continue it on the learning page, or delete it. */
export function ConversationPage() {
  const { t } = useTranslation()
  usePageTitle(t('pages.conversation.title'))
  const auth = useAuth()
  const { id = '' } = useParams()

  return (
    <>
      <PageHeading>{t('pages.conversation.title')}</PageHeading>
      {auth.status === 'loading' && <AccountLoading />}
      {auth.status === 'guest' && <SignInRequired />}
      {auth.status === 'signedIn' && <SavedConversation key={id} id={id} />}
    </>
  )
}

type State =
  | { status: 'loading' }
  | { status: 'notFound' }
  | { status: 'error'; message: string }
  | { status: 'ready'; conversation: ConversationDetail }

function toConversationMessages(detail: ConversationDetail): ConversationMessage[] {
  return detail.messages.map((m) => ({
    id: m.id,
    role: m.role,
    content: m.content,
    ...(m.role === 'assistant' ? { grounded: Boolean(m.grounded), sources: m.sources } : {}),
  }))
}

function SavedConversation({ id }: { id: string }) {
  const { t, i18n } = useTranslation()
  const { forget } = useAuth()
  const navigate = useNavigate()
  const [state, setState] = useState<State>({ status: 'loading' })

  useEffect(() => {
    let active = true
    getConversation(id)
      .then((conversation) => active && setState({ status: 'ready', conversation }))
      .catch((err: unknown) => {
        if (!active) return
        const code = errorCode(err)
        if (code === 'not_authenticated') {
          forget()
          void navigate('/login')
        } else if (code === 'conversation_not_found' || code === 'invalid_request') {
          setState({ status: 'notFound' })
        } else {
          setState({ status: 'error', message: describeError(t, err).message })
        }
      })
    return () => {
      active = false
    }
  }, [id, forget, navigate, t])

  const back = (
    <Link to="/history" className={`${linkClass} mt-6`}>
      {t('history.backToHistory')}
    </Link>
  )

  if (state.status === 'loading') return <AccountLoading />
  if (state.status === 'notFound' || state.status === 'error') {
    return (
      <>
        <p className="mt-4 text-lg font-bold text-red-800">
          {state.status === 'notFound' ? t('account.errors.conversation_not_found') : state.message}
        </p>
        {back}
      </>
    )
  }

  const { conversation } = state
  const messages = toConversationMessages(conversation)

  function continueConversation() {
    // The learning page picks this up from sessionStorage and tells the server to keep
    // adding to the same saved conversation.
    saveConversation({ id: newId(), serverId: conversation.id, messages })
    if (conversation.subject) rememberSubject(conversation.subject)
    void navigate('/learn')
  }

  async function remove() {
    try {
      await deleteConversation(conversation.id)
      announce(t('history.deleted'))
      void navigate('/history')
    } catch (err) {
      announce(describeError(t, err).message, 'assertive')
    }
  }

  return (
    <>
      <p lang="my" className="mt-4 text-2xl font-bold">
        {conversation.title}
      </p>
      <p className="mt-2 text-lg">
        {t('history.summary', {
          subject: conversation.subject
            ? t(`tutor.subjects.${conversation.subject}`)
            : t('history.noSubject'),
          count: conversation.question_count,
          date: formatDateTime(conversation.updated_at, i18n.language),
        })}
      </p>
      <p className="text-lg">
        {t('history.started', { date: formatDateTime(conversation.created_at, i18n.language) })}
      </p>

      <div className="mt-6 flex flex-wrap gap-3">
        <button type="button" onClick={continueConversation} className={primaryButton}>
          {t('history.continue')}
        </button>
      </div>

      <section aria-labelledby="saved-conversation" className="mt-8">
        <h2 id="saved-conversation" className="text-2xl font-bold">
          {t('tutor.conversationTitle')}
        </h2>
        <Conversation messages={messages} />
        {messages.length > 0 && (
          <BrailleExport
            source={{
              kind: 'text',
              text: messages
                .map(
                  (m) =>
                    `${m.role === 'user' ? t('tutor.youLabel') : t('tutor.tutorLabel')}: ${m.content}`,
                )
                .join('\n\n'),
              language: 'my',
              filenameBase: conversation.title,
            }}
          />
        )}
      </section>

      <div className="mt-8 space-y-4">
        <ConfirmButton
          label={t('history.delete')}
          question={t('history.deleteConfirm')}
          confirmLabel={t('settings.confirmYes')}
          cancelLabel={t('settings.cancel')}
          cancelledMessage={t('settings.cancelled')}
          busyLabel={t('settings.deleting')}
          onConfirm={remove}
        />
        <div>{back}</div>
      </div>
    </>
  )
}
