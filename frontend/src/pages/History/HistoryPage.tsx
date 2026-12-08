import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { announce } from '../../accessibility/announcements'
import { usePageTitle } from '../../accessibility/usePageTitle'
import { useAuth } from '../../auth/authContext'
import { secondaryButton } from '../../components/AudioPlayer/AudioPlayer'
import { AccountLoading, SignInRequired } from '../../components/Auth/SignInRequired'
import { linkClass } from '../../components/Form/styles'
import { PageHeading } from '../../components/PageHeading/PageHeading'
import {
  listConversations,
  listStudySessions,
  type ConversationSummary,
  type StudySession,
} from '../../services/account'
import { getProgressOverview, type QuizAttempt } from '../../services/progress'
import { formatDateTime, minutesBetween } from '../../utils/formatDate'
import { errorCode } from '../Account/accountErrors'

export const PAGE_SIZE = 20

/** Saved conversations (newest first) and study sessions of the signed-in student. */
export function HistoryPage() {
  const { t } = useTranslation()
  usePageTitle(t('pages.history.title'))
  const auth = useAuth()

  return (
    <>
      <PageHeading>{t('pages.history.title')}</PageHeading>
      {auth.status === 'loading' && <AccountLoading />}
      {auth.status === 'guest' && <SignInRequired />}
      {auth.status === 'signedIn' && auth.student && <History key={auth.student.user.id} />}
    </>
  )
}

type Loaded = {
  status: 'ready'
  conversations: ConversationSummary[]
  total: number
  sessions: StudySession[]
  quizAttempts: QuizAttempt[]
}
type State = { status: 'loading' } | { status: 'error' } | Loaded

function History() {
  const { t, i18n } = useTranslation()
  const { forget } = useAuth()
  const navigate = useNavigate()
  const [state, setState] = useState<State>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [loadingMore, setLoadingMore] = useState(false)
  const focusIndex = useRef<number | null>(null)
  const listRef = useRef<HTMLOListElement>(null)

  useEffect(() => {
    let active = true
    Promise.all([
      listConversations(PAGE_SIZE, 0),
      listStudySessions(),
      getProgressOverview().catch(() => null),
    ])
      .then(([page, studies, progress]) => {
        if (!active) return
        setState({
          status: 'ready',
          ...page,
          sessions: studies.sessions,
          quizAttempts: progress?.quiz_attempts ?? [],
        })
      })
      .catch((err: unknown) => {
        if (!active) return
        if (errorCode(err) === 'not_authenticated') {
          forget()
          void navigate('/login')
          return
        }
        setState({ status: 'error' })
        announce(t('history.loadFailed'), 'assertive')
      })
    return () => {
      active = false
    }
  }, [attempt, forget, navigate, t])

  // After "Show more", focus the first newly loaded conversation.
  useEffect(() => {
    if (focusIndex.current === null || state.status !== 'ready') return
    const links = listRef.current?.querySelectorAll<HTMLAnchorElement>('a')
    links?.[focusIndex.current]?.focus()
    focusIndex.current = null
  }, [state])

  function retry() {
    setState({ status: 'loading' })
    setAttempt((n) => n + 1)
  }

  async function showMore() {
    if (state.status !== 'ready' || loadingMore) return
    setLoadingMore(true)
    try {
      const page = await listConversations(PAGE_SIZE, state.conversations.length)
      focusIndex.current = state.conversations.length
      setState({ ...state, conversations: [...state.conversations, ...page.conversations] })
    } catch {
      announce(t('history.loadFailed'), 'assertive')
    } finally {
      setLoadingMore(false)
    }
  }

  const subjectName = (subject: string | null) =>
    subject ? t(`tutor.subjects.${subject}`) : t('history.noSubject')

  if (state.status === 'loading') return <AccountLoading />
  if (state.status === 'error') {
    return (
      <div className="mt-4 space-y-3">
        <p className="text-lg font-bold text-red-800">{t('history.loadFailed')}</p>
        <button type="button" onClick={retry} className={secondaryButton}>
          {t('history.retry')}
        </button>
      </div>
    )
  }

  return (
    <>
      <p className="mt-2 text-lg">{t('history.intro')}</p>

      <section aria-labelledby="history-conversations" className="mt-8">
        <h2 id="history-conversations" className="text-2xl font-bold">
          {t('history.conversationsTitle')}
        </h2>
        {state.conversations.length === 0 ? (
          <p className="mt-4 text-lg">{t('history.empty')}</p>
        ) : (
          <ol ref={listRef} className="mt-4 space-y-4">
            {state.conversations.map((c) => (
              <li key={c.id} className="rounded-lg border-2 border-gray-300 p-4">
                <Link
                  to={`/history/${c.id}`}
                  lang="my"
                  aria-describedby={`conversation-${c.id}-summary`}
                  className={`${linkClass} text-xl font-bold`}
                >
                  {c.title}
                </Link>
                <p id={`conversation-${c.id}-summary`} className="mt-1 text-base">
                  {t('history.summary', {
                    subject: subjectName(c.subject),
                    count: c.question_count,
                    date: formatDateTime(c.updated_at, i18n.language),
                  })}
                </p>
              </li>
            ))}
          </ol>
        )}
        {state.conversations.length < state.total && (
          <button
            type="button"
            onClick={() => void showMore()}
            aria-disabled={loadingMore}
            aria-busy={loadingMore}
            className={`${secondaryButton} mt-4`}
          >
            {loadingMore ? t('history.loading') : t('history.showMore')}
          </button>
        )}
      </section>

      <section aria-labelledby="history-sessions" className="mt-10">
        <h2 id="history-sessions" className="text-2xl font-bold">
          {t('history.sessionsTitle')}
        </h2>
        {state.sessions.length === 0 ? (
          <p className="mt-4 text-lg">{t('history.sessionsEmpty')}</p>
        ) : (
          <ul className="mt-4 list-disc space-y-2 ps-8 text-lg">
            {state.sessions.map((s) => {
              const params = {
                subject: subjectName(s.subject),
                date: formatDateTime(s.started_at, i18n.language),
                count: s.questions_asked,
              }
              return (
                <li key={s.id}>
                  {s.ended_at
                    ? t('history.session', {
                        ...params,
                        minutes: minutesBetween(s.started_at, s.ended_at),
                      })
                    : t('history.sessionNoEnd', params)}
                </li>
              )
            })}
          </ul>
        )}
      </section>

      <section aria-labelledby="history-scores" className="mt-10">
        <h2 id="history-scores" className="text-2xl font-bold">
          {t('history.scoresTitle')}
        </h2>
        {state.quizAttempts.length === 0 ? (
          <p className="mt-4 text-lg">{t('history.scoresEmpty')}</p>
        ) : (
          <>
            <ul className="mt-4 list-disc space-y-2 ps-8 text-lg">
              {state.quizAttempts.map((q) => (
                <li key={q.id}>
                  {q.finished_at
                    ? t('history.scoreAttempt', {
                        title: q.book_title,
                        score: q.score,
                        total: q.total,
                        date: formatDateTime(q.finished_at, i18n.language),
                      })
                    : t('history.scoreInProgress', {
                        title: q.book_title,
                        done: q.current_index,
                        total: q.total,
                        score: q.score,
                        date: formatDateTime(q.started_at, i18n.language),
                      })}
                </li>
              ))}
            </ul>
            <div className="mt-4">
              <Link to="/study" className={linkClass}>
                {t('history.resumeInStudy')}
              </Link>
            </div>
          </>
        )}
      </section>
    </>
  )
}
