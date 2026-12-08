import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { announce } from '../../accessibility/announcements'
import { playEarcon } from '../../accessibility/earcons'
import { useKeyboardShortcuts } from '../../accessibility/keyboard'
import { secondaryButton } from '../../components/AudioPlayer/AudioPlayer'
import { primaryButton } from '../../components/Form/styles'
import { VoiceControls } from '../../components/VoiceControls/VoiceControls'
import { transcribeAudio, type AnswerLanguage } from '../../services/api'
import { answerQuestion, type AnswerResult, type QuizQuestion } from '../../services/library'
import { subscribeAppCommands } from '../../services/voiceCommands'
import { OPTION_LETTERS, SPOKEN } from './spoken'

interface Props {
  questions: QuizQuestion[]
  /** The book's language: questions, letters and spoken feedback use it. */
  language: AnswerLanguage
  /** Speak a text with the voice (returns false if speech is off or failed). */
  speak: (text: string) => void
  /** Stop the voice (e.g. when the student starts answering). */
  stopVoice: () => void
  onRestart: () => void
  onExit: () => void
  initialIndex?: number
  initialScore?: number
  onAnswerRecorded?: (progress: { currentIndex: number; score: number; finished: boolean }) => void
}

const OPTION_KEYS = ['Digit1', 'Digit2', 'Digit3', 'Digit4']
/** Demo: one letter key per answer (A = A or က, B = B or ခ, C = C or ဂ, D = D or ဃ).
 * Matched by physical key, so it also works with a Burmese keyboard layout. */
const LETTER_KEYS = ['KeyA', 'KeyB', 'KeyC', 'KeyD']

/** Plain letter keys must not fire while the student types in a text field. */
function isTyping(): boolean {
  const el = document.activeElement
  return (
    el instanceof HTMLInputElement ||
    el instanceof HTMLTextAreaElement ||
    el instanceof HTMLSelectElement ||
    (el instanceof HTMLElement && el.isContentEditable)
  )
}

/**
 * One question at a time: it is read aloud with its four options; the student answers by
 * voice (letter, number or the answer's words), with the buttons, with the letter keys A-D,
 * or with Alt+Shift+1-4.
 * The feedback says whether it was right, which answer is right, why, and the page.
 */
export function QuizRunner({
  questions,
  language,
  speak,
  stopVoice,
  onRestart,
  onExit,
  initialIndex = 0,
  initialScore = 0,
  onAnswerRecorded,
}: Props) {
  const { t } = useTranslation()
  const [index, setIndex] = useState(
    Math.min(Math.max(0, initialIndex), Math.max(0, questions.length - 1)),
  )
  const [result, setResult] = useState<AnswerResult | null>(null)
  const [score, setScore] = useState(initialScore)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const feedbackRef = useRef<HTMLDivElement>(null)
  const nextRef = useRef<HTMLButtonElement>(null)

  const say = SPOKEN[language]
  const letters = OPTION_LETTERS[language]
  const question = questions[index]

  const readQuestion = useCallback(() => {
    if (!question) return
    const parts = [
      ...(index === 0 && initialIndex === 0 ? [say.quizIntro] : []),
      say.question(index + 1, questions.length),
      question.question,
      ...question.options.map((o, i) => say.option(letters[i], o)),
    ]
    speak(parts.join(' '))
  }, [question, index, initialIndex, questions.length, say, letters, speak])

  // Latest values for the effects below, which must run only when the question changes.
  const latest = useRef({ readQuestion, speak, finalText: '' })
  useEffect(() => {
    latest.current = { readQuestion, speak, finalText: say.done(score, questions.length) }
  })

  // A new question: focus its heading (the screen reader reads it) and read it aloud.
  useEffect(() => {
    if (done) return
    headingRef.current?.focus()
    latest.current.readQuestion()
  }, [index, done])

  const showResult = useCallback(
    (answer: AnswerResult) => {
      if (!answer.understood || answer.correct_index === null) {
        void playEarcon('error')
        announce(say.notUnderstood, 'assertive')
        speak(say.notUnderstood)
        return
      }
      setResult(answer)
      const nextScore = answer.correct ? score + 1 : score
      if (answer.correct) setScore(nextScore)
      onAnswerRecorded?.({
        currentIndex: index + 1,
        score: nextScore,
        finished: index + 1 >= questions.length,
      })
      const letter = letters[answer.correct_index]
      const spoken = [
        answer.correct ? say.correct : say.wrong(letter, answer.correct_option ?? ''),
        answer.explanation ?? '',
        answer.page ? say.seePage(answer.page, answer.last_page) : '',
      ]
        .filter(Boolean)
        .join(' ')
      // Short notice for the screen reader; the voice reads the whole feedback, and it is
      // on the screen (focus moves to it) to read again.
      announce(answer.correct ? t('quiz.correct') : t('quiz.wrong'))
      speak(spoken)
      window.setTimeout(() => feedbackRef.current?.focus(), 0)
    },
    [index, letters, onAnswerRecorded, questions.length, say, score, speak, t],
  )

  const choose = useCallback(
    async (answer: { index: number } | { text: string }) => {
      if (!question || result || busy) return false
      stopVoice()
      setBusy(true)
      try {
        showResult(await answerQuestion(question.id, answer))
      } catch {
        void playEarcon('error')
        announce(t('quiz.checkFailed'), 'assertive')
      } finally {
        setBusy(false)
      }
      return true
    },
    [question, result, busy, stopVoice, showResult, t],
  )

  const onRecorded = useCallback(
    async ({ blob }: { blob: Blob }) => {
      if (!question || result) return
      setBusy(true)
      announce(t('quiz.checking'))
      try {
        const heard = await transcribeAudio(blob, { language })
        setBusy(false)
        await choose({ text: heard.text })
      } catch {
        setBusy(false)
        void playEarcon('error')
        announce(say.notUnderstood, 'assertive')
        speak(say.notUnderstood)
      }
    },
    [question, result, language, choose, say, speak, t],
  )

  function next() {
    stopVoice()
    setResult(null)
    if (index + 1 >= questions.length) {
      setDone(true)
      return
    }
    setIndex((i) => i + 1)
  }

  // Voice commands while a quiz is on screen: next / restart / exit / read again.
  const controlRef = useRef({ next, readQuestion, onRestart, onExit, result, done })
  useEffect(() => {
    controlRef.current = { next, readQuestion, onRestart, onExit, result, done }
  })
  useEffect(() => {
    return subscribeAppCommands(({ action, target }) => {
      if (action !== 'quiz_control') return
      const control = controlRef.current
      if (control.done) return
      if (target === 'next') {
        if (control.result) control.next()
      } else if (target === 'restart') {
        control.onRestart()
      } else if (target === 'exit') {
        control.onExit()
      } else if (target === 'read_again') {
        if (!control.result) control.readQuestion()
      }
    })
  }, [])

  // The end: announce the score and read it aloud.
  const doneRef = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (!done) return
    doneRef.current?.focus()
    latest.current.speak(latest.current.finalText)
  }, [done])

  useKeyboardShortcuts([
    ...OPTION_KEYS.map((code, i) => ({
      code,
      modifiers: 'alt+shift' as const,
      handler: () => {
        if (done || result) return false
        void choose({ index: i })
      },
    })),
    ...LETTER_KEYS.map((code, i) => ({
      code,
      modifiers: 'none' as const,
      handler: () => {
        if (done || result || isTyping()) return false
        void choose({ index: i })
      },
    })),
  ])

  if (done) {
    return (
      <section aria-labelledby="quiz-done" className="mt-6">
        <h3 id="quiz-done" ref={doneRef} tabIndex={-1} className="text-2xl font-bold">
          {t('quiz.score', { score, total: questions.length })}
        </h3>
        <div className="mt-4 flex flex-wrap gap-3">
          <button type="button" onClick={onRestart} className={primaryButton}>
            {t('quiz.again')}
          </button>
          <button type="button" onClick={onExit} className={secondaryButton}>
            {t('quiz.back')}
          </button>
        </div>
      </section>
    )
  }

  if (!question) return null

  return (
    <section aria-labelledby="quiz-question" className="mt-6">
      <h3
        id="quiz-question"
        ref={headingRef}
        tabIndex={-1}
        className="text-2xl font-bold focus:outline-4 focus:outline-offset-4 focus:outline-blue-800"
      >
        {t('quiz.questionOf', { n: index + 1, total: questions.length })}
      </h3>
      <p lang={language} className="mt-3 text-xl">
        {question.question}
      </p>

      <ul className="mt-4 space-y-3" aria-label={t('quiz.choices')}>
        {question.options.map((option, i) => {
          const isRight = result?.correct_index === i
          const isChosenWrong = result && result.chosen_index === i && !result.correct
          return (
            <li key={i}>
              <button
                type="button"
                onClick={() => void choose({ index: i })}
                aria-disabled={Boolean(result) || busy}
                aria-keyshortcuts={`${'ABCD'[i]} Alt+Shift+${i + 1}`}
                className={`touch-target w-full rounded-lg border-2 px-4 py-3 text-start text-lg ${
                  isRight
                    ? 'border-green-800 bg-green-50 font-bold'
                    : isChosenWrong
                      ? 'border-red-800 bg-red-50'
                      : 'border-gray-700 bg-white hover:bg-gray-100'
                }`}
              >
                <span lang={language}>
                  {letters[i]}. {option}
                </span>
                {isRight && <span> ({t('quiz.rightAnswer')})</span>}
                {isChosenWrong && <span> ({t('quiz.yourAnswer')})</span>}
              </button>
            </li>
          )
        })}
      </ul>

      {!result && (
        <div className="mt-6">
          <p className="text-base">{t('quiz.howToAnswer')}</p>
          <VoiceControls onRecorded={(r) => void onRecorded(r)} onRecordStart={stopVoice} />
          <button type="button" onClick={readQuestion} className={`${secondaryButton} mt-3`}>
            {t('quiz.readAgain')}
          </button>
        </div>
      )}

      {result && (
        <div
          ref={feedbackRef}
          tabIndex={-1}
          data-testid="quiz-feedback"
          className={`mt-6 rounded-lg border-2 p-4 focus:outline-4 focus:outline-offset-4 focus:outline-blue-800 ${
            result.correct ? 'border-green-800 bg-green-50' : 'border-red-800 bg-red-50'
          }`}
        >
          <p className="text-xl font-bold">
            {result.correct ? t('quiz.correct') : t('quiz.wrong')}
          </p>
          <p lang={language} className="mt-2 text-lg">
            {result.correct
              ? result.explanation
              : `${say.wrong(letters[result.correct_index ?? 0], result.correct_option ?? '')} ${result.explanation ?? ''}`}
          </p>
          {result.page !== null && (
            <p className="mt-2 text-base">
              {result.last_page !== null && result.last_page !== result.page
                ? t('quiz.pages', { first: result.page, last: result.last_page })
                : t('quiz.page', { page: result.page })}
            </p>
          )}
          <button ref={nextRef} type="button" onClick={next} className={`${primaryButton} mt-4`}>
            {index + 1 >= questions.length ? t('quiz.finish') : t('quiz.next')}
          </button>
        </div>
      )}
    </section>
  )
}
