import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { announce } from '../../accessibility/announcements'
import { useKeyboardShortcuts } from '../../accessibility/keyboard'
import { usePageTitle } from '../../accessibility/usePageTitle'
import { secondaryButton } from '../../components/AudioPlayer/AudioPlayer'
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
import { QuizRunner } from './QuizRunner'
import { SPOKEN } from './spoken'

const WHOLE_BOOK = '__whole_book__'
const QUIZ_LENGTH = 5

type View =
  | { kind: 'choose' }
  | { kind: 'summary'; data: SummaryResponse }
  | { kind: 'quiz'; data: QuizResponse; round: number }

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

  const [books, setBooks] = useState<Book[] | null>(null)
  const [loadError, setLoadError] = useState(false)
  const [bookId, setBookId] = useState<string>('')
  const [chapter, setChapter] = useState<string>(WHOLE_BOOK)
  const [view, setView] = useState<View>({ kind: 'choose' })
  const [loading, setLoading] = useState(false)
  const [speakOn, setSpeakOn] = useState(() => readStorage(SPEAK_STORAGE_KEY) !== 'false')
  const viewHeadingRef = useRef<HTMLHeadingElement>(null)

  const audio = useAnswerAudio({
    onBlocked: () => announce(t('answerAudio.state.blocked'), 'assertive'),
  })
  const voice = useReadAloud(audio, () => announce(t('study.voiceFailed'), 'assertive'))

  useEffect(() => {
    let cancelled = false
    listBooks()
      .then((response) => {
        if (cancelled) return
        setBooks(response.books)
        const first = pickDefaultBook(response.books)
        if (first) setBookId(first.id)
      })
      .catch(() => !cancelled && setLoadError(true))
    return () => {
      cancelled = true
    }
  }, [])

  const book = books?.find((b) => b.id === bookId)
  const language: AnswerLanguage = book?.language ?? 'my'
  const chapterParam = chapter === WHOLE_BOOK ? null : chapter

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

  async function startSummary() {
    if (!book || loading) return
    audio.unlock() // inside the click: lets mobile browsers play the voice
    setLoading(true)
    announce(t('study.loading'))
    try {
      const data = await getSummary(book.id, chapterParam)
      setView({ kind: 'summary', data })
      focusView()
      if (data.parts.length === 0) {
        announce(t('study.noSummary'), 'assertive')
        return
      }
      announce(t('study.summaryReady'))
      if (speakOn) {
        const say = SPOKEN[data.language]
        const segments = data.parts.flatMap((p) => [
          ...(p.first_page !== null ? [say.pages(p.first_page, p.last_page)] : []),
          ...p.segments,
        ])
        void voice.read(segments, data.language)
      }
    } catch {
      announce(t('study.loadFailed'), 'assertive')
    } finally {
      setLoading(false)
    }
  }

  async function startQuiz() {
    if (!book || loading) return
    audio.unlock()
    setLoading(true)
    announce(t('study.loading'))
    try {
      const data = await getQuiz(book.id, chapterParam, QUIZ_LENGTH)
      if (data.questions.length === 0) {
        announce(t('study.noQuiz'), 'assertive')
        return
      }
      setView((v) => ({ kind: 'quiz', data, round: v.kind === 'quiz' ? v.round + 1 : 1 }))
    } catch {
      announce(t('study.loadFailed'), 'assertive')
    } finally {
      setLoading(false)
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
          <section aria-labelledby="study-book-title" className="mt-8">
            <h2 id="study-book-title" tabIndex={-1} className="text-2xl font-bold">
              {t('study.chooseBook')}
            </h2>
            <fieldset className="mt-3">
              <legend className="sr-only">{t('study.chooseBook')}</legend>
              <ul className="space-y-3">
                {books.map((b) => {
                  const usable = b.parts_ready > 0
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
              {view.data.parts.map((part) => (
                <li key={part.id} className="rounded-lg border-2 border-gray-300 p-4">
                  <h3 className="text-lg font-bold">
                    {part.chapter && <span lang={view.data.language}>{part.chapter} · </span>}
                    {part.first_page !== null &&
                      (part.last_page !== null && part.last_page !== part.first_page
                        ? t('study.pages', { first: part.first_page, last: part.last_page })
                        : t('study.page', { page: part.first_page }))}
                  </h3>
                  <p lang={view.data.language} className="mt-2 text-xl">
                    {part.summary}
                  </p>
                </li>
              ))}
            </ol>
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
