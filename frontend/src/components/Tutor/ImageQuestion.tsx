import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { announce } from '../../accessibility/announcements'
import { playEarcon } from '../../accessibility/earcons'
import { ApiError, extractImageText, type AnswerLanguage } from '../../services/api'
import { secondaryButton } from '../AudioPlayer/AudioPlayer'
import { inputClass } from '../Form/styles'
import { MAX_QUESTION_CHARS } from './QuestionForm'

interface Props {
  language: AnswerLanguage
  onAsk: (question: string) => Promise<boolean>
  onExtracted: (text: string) => void
}

const KNOWN_OCR_ERRORS = new Set([
  'ocr_unavailable',
  'bad_image',
  'no_text',
  'zawgyi',
  'unsupported_type',
  'content_mismatch',
  'too_large',
  'empty',
  'rate_limited',
  'network',
  'timeout',
  'ocr_failed',
])

/**
 * Ask the tutor from a photo of a textbook page (Computer Vision / OCR).
 * Extracted text can either be sent directly for an explanation or placed into the
 * typed question box so the student can edit or ask a follow-up question about it.
 */
export function ImageQuestion({ language, onAsk, onExtracted }: Props) {
  const { t } = useTranslation()
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [extracted, setExtracted] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const errorRef = useRef<HTMLParagraphElement>(null)

  async function runOcr(action: 'explain' | 'copy') {
    if (busy) return
    if (!file) {
      const msg = t('imageOcr.errors.noFile')
      setError(msg)
      announce(msg, 'assertive')
      window.setTimeout(() => fileRef.current?.focus(), 0)
      return
    }
    setBusy(true)
    setError(null)
    announce(t('imageOcr.reading'))
    try {
      const result = await extractImageText(file, { language })
      setExtracted(result.text)
      if (action === 'copy') {
        onExtracted(result.text.slice(0, MAX_QUESTION_CHARS))
        announce(t('imageOcr.copied', { text: result.text.slice(0, 120) }))
      } else {
        const prefix = t('imageOcr.explainPrefix')
        const budget = Math.max(100, MAX_QUESTION_CHARS - prefix.length - 2)
        const prompt = `${prefix}\n\n${result.text.slice(0, budget)}`
        announce(t('imageOcr.asking'))
        await onAsk(prompt)
      }
      setFile(null)
      if (fileRef.current) fileRef.current.value = ''
    } catch (err) {
      void playEarcon('error')
      const code =
        err instanceof ApiError && KNOWN_OCR_ERRORS.has(err.code) ? err.code : 'ocr_failed'
      const msg = t(`imageOcr.errors.${code}`)
      setError(msg)
      announce(msg, 'assertive')
      window.setTimeout(() => errorRef.current?.focus(), 0)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-4 space-y-3">
      <p
        ref={errorRef}
        tabIndex={-1}
        className={error ? 'text-lg font-bold text-red-800' : 'sr-only'}
      >
        {error ?? ''}
      </p>
      <label htmlFor="page-image-input" className="block text-lg font-bold">
        {t('imageOcr.label')}
      </label>
      <p id="page-image-hint" className="text-base">
        {t('imageOcr.hint')}
      </p>
      <input
        ref={fileRef}
        id="page-image-input"
        type="file"
        accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp"
        capture="environment"
        aria-describedby="page-image-hint"
        onChange={(event) => {
          setError(null)
          setFile(event.target.files?.[0] ?? null)
        }}
        className={inputClass}
      />
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          aria-disabled={busy}
          aria-busy={busy}
          onClick={() => void runOcr('explain')}
          className={secondaryButton}
        >
          {busy ? t('imageOcr.readingButton') : t('imageOcr.explainButton')}
        </button>
        <button
          type="button"
          aria-disabled={busy}
          aria-busy={busy}
          onClick={() => void runOcr('copy')}
          className={secondaryButton}
        >
          {t('imageOcr.copyButton')}
        </button>
      </div>
      {extracted && (
        <div className="rounded-lg border border-gray-400 bg-gray-50 p-3">
          <p className="text-base font-bold">{t('imageOcr.extractedTitle')}</p>
          <p lang={language} className="mt-1 whitespace-pre-wrap text-base">
            {extracted}
          </p>
        </div>
      )}
    </div>
  )
}
