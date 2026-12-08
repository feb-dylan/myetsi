import { useState, type FormEvent, type KeyboardEvent, type RefObject } from 'react'
import { useTranslation } from 'react-i18next'

import { secondaryButton } from '../AudioPlayer/AudioPlayer'

/** Matches the backend limit (TUTOR_MAX_QUESTION_CHARS). */
export const MAX_QUESTION_CHARS = 1000

interface Props {
  busy: boolean
  /** Resolves true when the question was answered; the box is then cleared. */
  onAsk: (question: string) => Promise<boolean>
  value?: string
  onValueChange?: (value: string) => void
  textareaRef?: RefObject<HTMLTextAreaElement | null>
}

/**
 * Typed questions. Needed besides voice: the speech model only knows Burmese syllables, so
 * English terms ("Photosynthesis", "DNA") can only be typed.
 *
 * Enter sends, Shift+Enter adds a line. Enter is ignored while an input method is still
 * composing a character (Burmese keyboards), so it never sends half a word.
 * The button uses aria-disabled rather than disabled while busy, so it keeps focus.
 */
export function QuestionForm({ busy, onAsk, value, onValueChange, textareaRef }: Props) {
  const { t } = useTranslation()
  const [internal, setInternal] = useState('')
  const question = value ?? internal
  const setQuestion = onValueChange ?? setInternal

  async function submit() {
    if (busy) return
    // Keep the text if it failed, so the student can try again without retyping.
    if (await onAsk(question)) setQuestion('')
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    void submit()
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    void submit()
  }

  return (
    <form onSubmit={onSubmit} className="mt-4 space-y-3">
      <label htmlFor="tutor-question" className="block text-lg font-bold">
        {t('tutor.questionLabel')}
      </label>
      <p id="tutor-question-hint" className="text-base">
        {t('tutor.questionHint')}
      </p>
      <textarea
        ref={textareaRef}
        id="tutor-question"
        lang="my"
        rows={3}
        maxLength={MAX_QUESTION_CHARS}
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
        onKeyDown={onKeyDown}
        aria-describedby="tutor-question-hint"
        className="w-full rounded-lg border-2 border-gray-700 p-3 text-xl"
      />
      <button type="submit" aria-disabled={busy} aria-busy={busy} className={secondaryButton}>
        {busy ? t('tutor.asking') : t('tutor.ask')}
      </button>
    </form>
  )
}
