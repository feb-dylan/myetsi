import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { announce } from '../../accessibility/announcements'
import { playEarcon } from '../../accessibility/earcons'
import type { AnswerLanguage } from '../../services/api'
import {
  downloadBrailleFile,
  getBookBraille,
  safeBrailleFilename,
  translateToBraille,
  type BrailleResult,
} from '../../services/braille'
import { secondaryButton } from '../AudioPlayer/AudioPlayer'

type Source =
  | { kind: 'text'; text: string; language: AnswerLanguage; filenameBase: string }
  | {
      kind: 'book'
      bookId: string
      title: string
      language: AnswerLanguage
      chapter?: string | null
      source?: 'text' | 'summary'
    }

interface Props {
  source: Source
}

/**
 * Accessible Braille export: downloads embosser-ready `.brf` or shows/downloads Unicode
 * Braille for refreshable Braille displays and screen readers.
 */
export function BrailleExport({ source }: Props) {
  const { t } = useTranslation()
  const checkboxId = useId()
  const [contracted, setContracted] = useState(false)
  const [busy, setBusy] = useState(false)
  const [preview, setPreview] = useState<BrailleResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  const language = source.language
  const filenameBase = source.kind === 'book' ? source.title : source.filenameBase

  async function fetchBraille(): Promise<BrailleResult> {
    if (source.kind === 'book') {
      return getBookBraille(source.bookId, {
        chapter: source.chapter,
        source: source.source ?? 'text',
        contracted,
      })
    }
    return translateToBraille(source.text, source.language, { contracted })
  }

  async function handleDownload(format: 'brf' | 'unicode') {
    if (busy) return
    setBusy(true)
    setError(null)
    announce(t('braille.generating'))
    try {
      const data = await fetchBraille()
      setPreview(data)
      if (format === 'brf') {
        downloadBrailleFile(data.brf, safeBrailleFilename(filenameBase, 'brf'))
        announce(t('braille.downloadedBrf', { pages: data.pages }))
      } else {
        downloadBrailleFile(data.unicode, safeBrailleFilename(filenameBase, 'braille.txt'))
        announce(t('braille.downloadedUnicode', { pages: data.pages }))
      }
    } catch {
      void playEarcon('error')
      const msg = t('braille.failed')
      setError(msg)
      announce(msg, 'assertive')
    } finally {
      setBusy(false)
    }
  }

  async function handlePreview() {
    if (busy) return
    if (preview) {
      setPreview(null)
      return
    }
    setBusy(true)
    setError(null)
    announce(t('braille.generating'))
    try {
      const data = await fetchBraille()
      setPreview(data)
      announce(t('braille.previewReady', { pages: data.pages }))
    } catch {
      void playEarcon('error')
      const msg = t('braille.failed')
      setError(msg)
      announce(msg, 'assertive')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-4 rounded-lg border-2 border-gray-300 p-4">
      <p className="text-lg font-bold">{t('braille.title')}</p>
      {language === 'my' && (
        <div className="mt-2 flex items-start gap-3">
          <input
            id={checkboxId}
            type="checkbox"
            checked={contracted}
            onChange={(event) => {
              setContracted(event.target.checked)
              setPreview(null)
            }}
            className="mt-1 h-6 w-6 shrink-0"
          />
          <label htmlFor={checkboxId} className="text-base font-bold">
            {t('braille.contracted')}
          </label>
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-3">
        <button
          type="button"
          data-braille-brf-button
          aria-disabled={busy}
          aria-busy={busy}
          onClick={() => void handleDownload('brf')}
          className={secondaryButton}
        >
          {t('braille.downloadBrf')}
        </button>
        <button
          type="button"
          aria-disabled={busy}
          aria-busy={busy}
          onClick={() => void handleDownload('unicode')}
          className={secondaryButton}
        >
          {t('braille.downloadUnicode')}
        </button>
        <button
          type="button"
          aria-disabled={busy}
          aria-busy={busy}
          aria-expanded={preview !== null}
          onClick={() => void handlePreview()}
          className={secondaryButton}
        >
          {preview ? t('braille.hidePreview') : t('braille.showPreview')}
        </button>
      </div>
      {error && <p className="mt-3 text-base font-bold text-red-800">{error}</p>}
      {preview && (
        <div className="mt-3">
          <p className="text-base font-bold">{t('braille.pagesInfo', { pages: preview.pages })}</p>
          <pre
            aria-label={t('braille.previewLabel')}
            className="mt-2 max-h-60 overflow-auto rounded border border-gray-400 bg-gray-50 p-3 text-lg"
          >
            {preview.unicode}
          </pre>
        </div>
      )}
    </div>
  )
}
