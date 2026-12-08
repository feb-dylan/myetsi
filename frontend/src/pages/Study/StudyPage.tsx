import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import { announce } from '../../accessibility/announcements'
import { useKeyboardShortcuts } from '../../accessibility/keyboard'
import { usePageTitle } from '../../accessibility/usePageTitle'
import { useAuth } from '../../auth/authContext'
import { secondaryButton } from '../../components/AudioPlayer/AudioPlayer'
import { BrailleExport } from '../../components/Braille/BrailleExport'
import { inputClass, primaryButton } from '../../components/Form/styles'
import { PageHeading } from '../../components/PageHeading/PageHeading'
import { AnswerAudioControls } from '../../components/Tutor/AnswerAudioControls'
import { useAnswerAudio } from '../../hooks/useAnswerAudio'
import { splitForSpeech, useReadAloud } from '../../hooks/useReadAloud'
import type { AnswerLanguage } from '../../services/api'
import {
  getQuiz,
  getSummary,
  listBooks,
  type Book,
  type QuizResponse,
  type SummaryResponse,
} from '../../services/library'
import {
  loadAnswerLanguage,
  readStorage,
  rememberSpeak,
  SPEAK_STORAGE_KEY,
} from '../../services/preferences'
import {
  getProgressOverview,
  listGuestProgress,
  loadGuestActiveQuiz,
  resumeQuizAttempt,
  saveGuestSummaryProgress,
  saveSummaryProgress,
  startGuestQuizAttempt,
  startQuizAttempt,
  updateGuestQuizProgress,
  updateQuizAttempt,
  type BookProgress,
} from '../../services/progress'
import { subscribeAppCommands } from '../../services/voiceCommands'
import { QuizRunner } from './QuizRunner'
import { SPOKEN } from './spoken'

const WHOLE_BOOK = '__whole_book__'
const QUIZ_LENGTH = 5

type View =
  | { kind: 'choose' }
  | {
      kind: 'summary'
      data: SummaryResponse
      activePartIndex: number
      chapter: string | null
    }
  | {
      kind: 'quiz'
      data: QuizResponse
      round: number
      attemptId: string | null
      initialIndex: number
      initialScore: number
    }

function pickDefaultBook(books: Book[]): Book | undefined {
  const usable = books.filter((b) => b.parts_ready > 0)
  const language = loadAnswerLanguage()
  return usable.find((b) => b.language === language) ?? usable[0]
}

/**
 * Summaries and quizzes from the library's books. Everything is made in advance, so it
 * starts at once. The voice reads in the book's language (Burmese or English); the
 * screen reader gets short notices only, so the two never talk over each other.
 */
export function StudyPage() {
  const { t } = useTranslation()
  usePageTitle(t('pages.study.title'))
  const auth = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const initialActionRef = useRef(searchParams.get('action'))
  const [books, setBooks] = useState<Book[] | null>(null)
  const [loadError, setLoadError] = useState(false)
  const [bookId, setBookId] = useState<string>('')
  const [chapter, setChapter] = useState<string>(WHOLE_BOOK)
  const [view, setView] = useState<View>({ kind: 'choose' })
  const [loading, setLoading] = useState(false)
  const [speakOn, setSpeakOn] = useState(() => readStorage(SPEAK_STORAGE_KEY) !== 'false')
  const [progressList, setProgressList] = useState<BookProgress[]>(() => listGuestProgress())
  const viewHeadingRef = useRef<HTMLHeadingElement>(null)

  const audio = useAnswerAudio({
    onBlocked: () => announce(t('answerAudio.state.blocked'), 'assertive'),
  })
  const voice = useReadAloud(audio, () => announce(t('study.voiceFailed'), 'assertive'))

  const book = books?.find((b) => b.id === bookId)
  const language: AnswerLanguage = book?.language ?? 'my'
  const chapterParam = chapter === WHOLE_BOOK ? null : chapter
  const signedIn = auth.status === 'signedIn'

  const progressMap = useMemo(
    () => new Map(progressList.map((entry) => [entry.book_id, entry])),
    [progressList],
  )
  const latestProgress = useMemo(
    () =>
      books
        ? progressList.find((entry) =>
            books.some((b) => b.id === entry.book_id && b.parts_ready > 0),
          )
        : undefined,
    [books, progressList],
  )

  function upsertProgress(next: BookProgress) {
    setProgressList((prev) => [next, ...prev.filter((p) => p.book_id !== next.book_id)])
  }

  async function persistSummary(
    activeBook: Book,
    activeChapter: string | null,
    partIndex: number,
    totalParts: number,
    completed: boolean,
  ) {
    if (signedIn) {
      try {
        const res = await saveSummaryProgress({
          bookId: activeBook.id,
          chapter: activeChapter,
          partIndex,
          totalParts,
          completed,
        })
        if (res.saved && res.progress) upsertProgress(res.progress)
      } catch {
        // Non-critical: student can still read without saving failing the screen.
      }
    } else {
      upsertProgress(
        saveGuestSummaryProgress({
          bookId: activeBook.id,
          bookTitle: activeBook.title,
          subject: activeBook.subject,
          language: activeBook.language,
          chapter: activeChapter,
          partIndex,
          totalParts,
          completed,
        }),
      )
    }
  }

  function speak(text: string, lang: AnswerLanguage = language) {
    if (!speakOn) return
    void voice.read(splitForSpeech(text), lang)
  }

  function stopVoice() {
    voice.cancel()
    audio.stop()
  }

  function focusView() {
    window.setTimeout(() => viewHeadingRef.current?.focus(), 0)
  }

  function readSummaryParts(data: SummaryResponse, fromPart: number) {
    if (!speakOn) return
    const say = SPOKEN[data.language]
    const segments = [
      ...(fromPart === 0 ? [say.summaryIntro(data.title)] : []),
      ...data.parts
        .slice(fromPart)
        .flatMap((p) => [
          ...(p.first_page !== null ? [say.pages(p.first_page, p.last_page)] : []),
          ...p.segments,
        ]),
    ]
    void voice.read(segments, data.language)
  }

  async function startSummary(
    overrideBook?: Book,
    options?: { fromPartIndex?: number; chapterOverride?: string | null },
  ) {
    const activeBook = overrideBook ?? book
    if (!activeBook || loading) return
    const activeChapter =
      options?.chapterOverride !== undefined
        ? options.chapterOverride
        : overrideBook
          ? null
          : chapterParam
    audio.unlock() // inside the click: lets mobile browsers play the voice
    setLoading(true)
    announce(t('study.loading'))
    try {
      const data = await getSummary(activeBook.id, activeChapter)
      const startPart = Math.min(
        Math.max(0, options?.fromPartIndex ?? 0),
        Math.max(0, data.parts.length - 1),
      )
      setView({ kind: 'summary', data, activePartIndex: startPart, chapter: activeChapter })
      if (startPart > 0) {
        window.setTimeout(() => document.getElementById(`summary-part-${startPart}`)?.focus(), 0)
      } else {
        focusView()
      }
      if (data.parts.length === 0) {
        announce(t('study.noSummary'), 'assertive')
        return
      }
      announce(t('study.summaryReady'))
      void persistSummary(
        activeBook,
        activeChapter,
        startPart,
        data.parts.length,
        startPart + 1 >= data.parts.length,
      )
      readSummaryParts(data, startPart)
    } catch {
      announce(t('study.loadFailed'), 'assertive')
    } finally {
      setLoading(false)
    }
  }

  function jumpToSummaryPart(partIndex: number) {
    if (view.kind !== 'summary') return
    stopVoice()
    const targetBook = books?.find((b) => b.id === view.data.book_id)
    setView({ ...view, activePartIndex: partIndex })
    if (targetBook) {
      void persistSummary(
        targetBook,
        view.chapter,
        partIndex,
        view.data.parts.length,
        partIndex + 1 >= view.data.parts.length,
      )
    }
    announce(t('study.bookmarkSaved', { n: partIndex + 1, total: view.data.parts.length }))
    window.setTimeout(() => document.getElementById(`summary-part-${partIndex}`)?.focus(), 0)
    readSummaryParts(view.data, partIndex)
  }

  function markSummaryDone() {
    if (view.kind !== 'summary') return
    const targetBook = books?.find((b) => b.id === view.data.book_id)
    const lastIndex = Math.max(0, view.data.parts.length - 1)
    if (targetBook) {
      void persistSummary(targetBook, view.chapter, lastIndex, view.data.parts.length, true)
    }
    announce(t('study.summaryMarkedDone'))
  }

  async function startQuiz(overrideBook?: Book, options?: { chapterOverride?: string | null }) {
    const activeBook = overrideBook ?? book
    if (!activeBook || loading) return
    const activeChapter =
      options?.chapterOverride !== undefined
        ? options.chapterOverride
        : overrideBook
          ? null
          : chapterParam
    audio.unlock()
    setLoading(true)
    announce(t('study.loading'))
    try {
      const data = await getQuiz(activeBook.id, activeChapter, QUIZ_LENGTH)
      if (data.questions.length === 0) {
        announce(t('study.noQuiz'), 'assertive')
        return
      }
      let attemptId: string | null = null
      if (signedIn) {
        try {
          const started = await startQuizAttempt({
            bookId: activeBook.id,
            chapter: activeChapter,
            questionIds: data.questions.map((q) => q.id),
          })
          attemptId = started.attempt?.id ?? null
          if (started.progress) upsertProgress(started.progress)
        } catch {
          // Non-critical: quiz continues even if progress tracking fails.
        }
      } else {
        const started = startGuestQuizAttempt({
          bookId: activeBook.id,
          bookTitle: activeBook.title,
          subject: activeBook.subject,
          language: activeBook.language,
          chapter: activeChapter,
          questions: data.questions,
        })
        attemptId = started.attemptId
        upsertProgress(started.progress)
      }
      setView((v) => ({
        kind: 'quiz',
        data,
        round: v.kind === 'quiz' ? v.round + 1 : 1,
        attemptId,
        initialIndex: 0,
        initialScore: 0,
      }))
    } catch {
      announce(t('study.loadFailed'), 'assertive')
    } finally {
      setLoading(false)
    }
  }

  async function resumeLastProgress() {
    if (!latestProgress || !books || loading) return
    const resumeBook = books.find((b) => b.id === latestProgress.book_id && b.parts_ready > 0)
    if (!resumeBook) return
    setBookId(resumeBook.id)
    setChapter(latestProgress.chapter ?? WHOLE_BOOK)

    if (latestProgress.active_attempt_id) {
      if (signedIn) {
        audio.unlock()
        setLoading(true)
        try {
          const resumed = await resumeQuizAttempt(latestProgress.active_attempt_id)
          if (resumed.questions.length > 0) {
            setView((v) => ({
              kind: 'quiz',
              data: {
                book_id: resumed.attempt.book_id,
                title: resumed.attempt.book_title,
                language: resumed.attempt.language,
                questions: resumed.questions,
              },
              round: v.kind === 'quiz' ? v.round + 1 : 1,
              attemptId: resumed.attempt.id,
              initialIndex: resumed.attempt.current_index,
              initialScore: resumed.attempt.score,
            }))
            return
          }
        } catch {
          // Fall back to starting a fresh quiz below.
        } finally {
          setLoading(false)
        }
      } else {
        const savedQuiz = loadGuestActiveQuiz(resumeBook.id)
        if (savedQuiz && savedQuiz.questions.length > 0) {
          audio.unlock()
          setView((v) => ({
            kind: 'quiz',
            data: {
              book_id: resumeBook.id,
              title: resumeBook.title,
              language: resumeBook.language,
              questions: savedQuiz.questions,
            },
            round: v.kind === 'quiz' ? v.round + 1 : 1,
            attemptId: latestProgress.active_attempt_id,
            initialIndex: savedQuiz.index,
            initialScore: savedQuiz.score,
          }))
          return
        }
      }
      await startQuiz(resumeBook, { chapterOverride: latestProgress.chapter })
      return
    }

    if (latestProgress.last_activity === 'summary') {
      await startSummary(resumeBook, {
        fromPartIndex: latestProgress.summary_part_index,
        chapterOverride: latestProgress.chapter,
      })
      return
    }

    await startQuiz(resumeBook, { chapterOverride: latestProgress.chapter })
  }

  function recordQuizProgress(progress: {
    currentIndex: number
    score: number
    finished: boolean
  }) {
    if (view.kind !== 'quiz') return
    if (signedIn && view.attemptId) {
      void updateQuizAttempt(view.attemptId, progress)
        .then((res) => {
          if (res.progress) upsertProgress(res.progress)
        })
        .catch(() => {
          // Non-critical.
        })
    } else {
      const updated = updateGuestQuizProgress({
        bookId: view.data.book_id,
        currentIndex: progress.currentIndex,
        score: progress.score,
        total: view.data.questions.length,
        finished: progress.finished,
      })
      if (updated) upsertProgress(updated)
    }
  }

  function backToChoice() {
    stopVoice()
    audio.reset()
    setView({ kind: 'choose' })
    window.setTimeout(() => document.getElementById('study-book-title')?.focus(), 0)
  }

  function changeSpeak(next: boolean) {
    setSpeakOn(next)
    rememberSpeak(next)
    if (!next) stopVoice()
  }

  const actionsRef = useRef({ startSummary, startQuiz, backToChoice, audio, voice, stopVoice })
  useEffect(() => {
    actionsRef.current = { startSummary, startQuiz, backToChoice, audio, voice, stopVoice }
  })

  useEffect(() => {
    let cancelled = false
    listBooks()
      .then((response) => {
        if (cancelled) return
        setBooks(response.books)
        const first = pickDefaultBook(response.books)
        if (first) {
          setBookId(first.id)
          const pending = initialActionRef.current
          if (pending) {
            initialActionRef.current = null
            setSearchParams({}, { replace: true })
            if (pending === 'summarize') {
              void actionsRef.current.startSummary(first)
            } else if (pending === 'quiz') {
              void actionsRef.current.startQuiz(first)
            } else if (pending === 'braille') {
              window.setTimeout(() => {
                const btn = document.querySelector<HTMLButtonElement>('[data-braille-brf-button]')
                btn?.focus()
                btn?.click()
              }, 0)
            }
          }
        }
      })
      .catch(() => !cancelled && setLoadError(true))
    return () => {
      cancelled = true
    }
  }, [setSearchParams])

  useEffect(() => {
    if (!signedIn) return
    let cancelled = false
    getProgressOverview()
      .then((overview) => {
        if (!cancelled) setProgressList(overview.books)
      })
      .catch(() => {
        // Non-critical: student can study normally without progress overview.
      })
    return () => {
      cancelled = true
    }
  }, [signedIn])

  useEffect(() => {
    return subscribeAppCommands(({ action, target }) => {
      if (action === 'study_action') {
        if (target === 'summarize') void actionsRef.current.startSummary()
        else if (target === 'quiz') void actionsRef.current.startQuiz()
      } else if (action === 'playback') {
        if (target === 'pause') actionsRef.current.audio.toggle()
        else if (target === 'resume') {
          if (actionsRef.current.audio.state === 'paused') actionsRef.current.audio.toggle()
        } else if (target === 'replay') actionsRef.current.audio.repeat()
        else if (target === 'stop') actionsRef.current.stopVoice()
        else if (target === 'braille') {
          // No Braille button in the summary/quiz views: back to the book list, then export.
          actionsRef.current.backToChoice()
          window.setTimeout(() => {
            document.querySelector<HTMLButtonElement>('[data-braille-brf-button]')?.click()
          }, 80)
        }
      }
    })
  }, [])

  useKeyboardShortcuts([
    { code: 'KeyP', modifiers: 'alt+shift', handler: () => audio.toggle() },
    { code: 'KeyA', modifiers: 'alt+shift', handler: () => audio.repeat() },
    {
      code: 'Escape',
      modifiers: 'none',
      handler: () => {
        if (!audio.stop()) return false
        voice.cancel()
        announce(t('answerAudio.state.stopped'))
      },
    },
  ])

  const showAudioControls = audio.hasAudio || audio.state === 'waiting'
  const audioControls = showAudioControls && (
    <AnswerAudioControls
      state={audio.state}
      onToggle={() => audio.toggle()}
      onRepeat={() => audio.repeat()}
      onStop={() => {
        stopVoice()
        announce(t('answerAudio.state.stopped'))
      }}
    />
  )

  return (
    <>
      <PageHeading>{t('pages.study.title')}</PageHeading>
      <p className="mt-2 text-lg">{t('study.intro')}</p>

      {loadError && (
        <p role="alert" className="mt-6 text-lg font-bold text-red-800">
          {t('study.loadFailed')}
        </p>
      )}
      {books === null && !loadError && <p className="mt-6 text-lg">{t('study.loadingBooks')}</p>}
      {books !== null && books.length === 0 && <p className="mt-6 text-lg">{t('study.noBooks')}</p>}

      {books !== null && books.length > 0 && view.kind === 'choose' && (
        <>
          {latestProgress && (
            <section
              aria-labelledby="study-resume-title"
              className="mt-6 rounded-lg border-2 border-blue-800 bg-blue-50 p-4 text-blue-950"
            >
              <h2 id="study-resume-title" className="text-xl font-bold">
                {t('study.resumeTitle')}
              </h2>
              <p className="mt-2 text-lg" lang={latestProgress.language}>
                {latestProgress.active_attempt_id &&
                (signedIn || loadGuestActiveQuiz(latestProgress.book_id))
                  ? t('study.resumeQuizDesc', {
                      title: latestProgress.book_title,
                      n: (latestProgress.active_attempt_index ?? 0) + 1,
                      total: latestProgress.active_attempt_total ?? 0,
                      score: latestProgress.active_attempt_score ?? 0,
                    })
                  : latestProgress.last_activity === 'summary'
                    ? t('study.resumeSummaryDesc', {
                        title: latestProgress.book_title,
                        n: latestProgress.summary_part_index + 1,
                        total: Math.max(1, latestProgress.summary_total_parts),
                      })
                    : t('study.resumeDoneQuizDesc', {
                        title: latestProgress.book_title,
                        last: latestProgress.quiz_last_score ?? 0,
                        total: latestProgress.quiz_total ?? 0,
                        best: latestProgress.quiz_best_score ?? latestProgress.quiz_last_score ?? 0,
                      })}
              </p>
              <button
                type="button"
                onClick={() => void resumeLastProgress()}
                aria-disabled={loading}
                className={`${primaryButton} mt-3`}
              >
                {latestProgress.active_attempt_id &&
                (signedIn || loadGuestActiveQuiz(latestProgress.book_id))
                  ? t('study.resumeQuizButton')
                  : latestProgress.last_activity === 'summary'
                    ? t('study.resumeSummaryButton')
                    : t('study.resumeAgainButton')}
              </button>
            </section>
          )}

          <section aria-labelledby="study-book-title" className="mt-8">
            <h2 id="study-book-title" tabIndex={-1} className="text-2xl font-bold">
              {t('study.chooseBook')}
            </h2>
            <fieldset className="mt-3">
              <legend className="sr-only">{t('study.chooseBook')}</legend>
              <ul className="space-y-3">
                {books.map((b) => {
                  const usable = b.parts_ready > 0
                  const bp = progressMap.get(b.id)
                  return (
                    <li key={b.id} className="flex items-start gap-3">
                      <input
                        id={`book-${b.id}`}
                        type="radio"
                        name="study-book"
                        value={b.id}
                        checked={bookId === b.id}
                        disabled={!usable}
                        onChange={() => {
                          setBookId(b.id)
                          setChapter(WHOLE_BOOK)
                        }}
                        aria-describedby={`book-${b.id}-info`}
                        className="mt-1 h-6 w-6 shrink-0"
                      />
                      <div>
                        <label
                          htmlFor={`book-${b.id}`}
                          className="text-lg font-bold"
                          lang={b.language}
                        >
                          {b.title}
                        </label>
                        <p id={`book-${b.id}-info`} className="text-base">
                          {t(`tutor.languages.${b.language}`)}
                          {' · '}
                          {b.status === 'ready' || (usable && b.parts_ready === b.parts_total)
                            ? t('study.ready')
                            : t('study.preparing', { done: b.parts_ready, total: b.parts_total })}
                          {bp?.quiz_last_score !== null &&
                            bp?.quiz_last_score !== undefined &&
                            bp.quiz_total !== null && (
                              <>
                                {' · '}
                                {t('study.bookQuizScore', {
                                  last: bp.quiz_last_score,
                                  total: bp.quiz_total,
                                  best: bp.quiz_best_score ?? bp.quiz_last_score,
                                })}
                              </>
                            )}
                          {bp && bp.quiz_last_score === null && bp.summary_total_parts > 0 && (
                            <>
                              {' · '}
                              {bp.summary_completed
                                ? t('study.bookSummaryDone')
                                : t('study.bookSummaryPos', {
                                    n: bp.summary_part_index + 1,
                                    total: bp.summary_total_parts,
                                  })}
                            </>
                          )}
                        </p>
                      </div>
                    </li>
                  )
                })}
              </ul>
            </fieldset>
          </section>

          {book && (
            <section aria-labelledby="study-chapter-title" className="mt-8">
              <h2 id="study-chapter-title" className="text-2xl font-bold">
                {t('study.chooseChapter')}
              </h2>
              <label htmlFor="study-chapter" className="mt-3 block text-lg font-bold">
                {t('study.chapter')}
              </label>
              <select
                id="study-chapter"
                value={chapter}
                onChange={(event) => setChapter(event.target.value)}
                className={inputClass}
              >
                <option value={WHOLE_BOOK}>{t('study.wholeBook')}</option>
                {book.chapters.map((c) => (
                  <option key={c.name ?? ''} value={c.name ?? ''} lang={book.language}>
                    {c.name ?? t('study.noChapterName')}
                  </option>
                ))}
              </select>

              <div className="mt-4 flex items-start gap-3">
                <input
                  id="study-speak"
                  type="checkbox"
                  checked={speakOn}
                  onChange={(event) => changeSpeak(event.target.checked)}
                  className="mt-1 h-6 w-6 shrink-0"
                />
                <label htmlFor="study-speak" className="text-lg font-bold">
                  {t('study.speak')}
                </label>
              </div>

              <div className="mt-6 flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => void startSummary()}
                  aria-disabled={loading}
                  className={primaryButton}
                >
                  {t('study.summarize')}
                </button>
                <button
                  type="button"
                  onClick={() => void startQuiz()}
                  aria-disabled={loading}
                  className={primaryButton}
                >
                  {t('study.quiz')}
                </button>
              </div>
              <BrailleExport
                source={{
                  kind: 'book',
                  bookId: book.id,
                  title: book.title,
                  language: book.language,
                  chapter: chapterParam,
                  source: 'text',
                }}
              />
            </section>
          )}
        </>
      )}

      {view.kind === 'summary' && (
        <section aria-labelledby="study-view-title" className="mt-8">
          <h2
            id="study-view-title"
            ref={viewHeadingRef}
            tabIndex={-1}
            className="text-2xl font-bold focus:outline-4 focus:outline-offset-4 focus:outline-blue-800"
          >
            {t('study.summaryTitle', { title: view.data.title })}
          </h2>
          {audioControls}
          {view.data.parts.length === 0 ? (
            <p className="mt-4 text-lg">{t('study.noSummary')}</p>
          ) : (
            <ol className="mt-4 space-y-4">
              {view.data.parts.map((part, idx) => (
                <li
                  key={part.id}
                  className={`rounded-lg border-2 p-4 ${
                    idx === view.activePartIndex
                      ? 'border-blue-800 bg-blue-50/40'
                      : 'border-gray-300'
                  }`}
                >
                  <h3
                    id={`summary-part-${idx}`}
                    tabIndex={-1}
                    className="text-lg font-bold focus:outline-4 focus:outline-offset-4 focus:outline-blue-800"
                  >
                    {part.chapter && <span lang={view.data.language}>{part.chapter} · </span>}
                    {part.first_page !== null &&
                      (part.last_page !== null && part.last_page !== part.first_page
                        ? t('study.pages', { first: part.first_page, last: part.last_page })
                        : t('study.page', { page: part.first_page }))}
                  </h3>
                  <p lang={view.data.language} className="mt-2 text-xl">
                    {part.summary}
                  </p>
                  {view.data.parts.length > 1 && (
                    <button
                      type="button"
                      onClick={() => jumpToSummaryPart(idx)}
                      className={`${secondaryButton} mt-3`}
                    >
                      {t('study.readFromHere', { n: idx + 1 })}
                    </button>
                  )}
                </li>
              ))}
            </ol>
          )}
          {view.data.parts.length > 1 && (
            <button type="button" onClick={markSummaryDone} className={`${secondaryButton} mt-4`}>
              {t('study.markSummaryFinished')}
            </button>
          )}
          {view.data.parts.length > 0 && (
            <BrailleExport
              source={{
                kind: 'text',
                text: view.data.parts
                  .map((p) => (p.chapter ? `${p.chapter}\n${p.summary}` : p.summary))
                  .join('\n\n'),
                language: view.data.language,
                filenameBase: `${view.data.title}-summary`,
              }}
            />
          )}
          <button type="button" onClick={backToChoice} className={`${secondaryButton} mt-6`}>
            {t('study.back')}
          </button>
        </section>
      )}

      {view.kind === 'quiz' && (
        <section aria-labelledby="study-quiz-title" className="mt-8">
          <h2 id="study-quiz-title" className="text-2xl font-bold">
            {t('study.quizTitle', { title: view.data.title })}
          </h2>
          {audioControls}
          <QuizRunner
            key={view.round}
            questions={view.data.questions}
            language={view.data.language}
            initialIndex={view.initialIndex}
            initialScore={view.initialScore}
            onAnswerRecorded={recordQuizProgress}
            speak={(text) => speak(text, view.data.language)}
            stopVoice={stopVoice}
            onRestart={() => void startQuiz()}
            onExit={backToChoice}
          />
        </section>
      )}
    </>
  )
}
