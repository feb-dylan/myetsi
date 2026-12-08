import { request, type AnswerLanguage } from './api'

export interface BrailleResult {
  unicode: string
  brf: string
  language: AnswerLanguage
  contracted: boolean
  pages: number
}

export interface BookBrailleResult extends BrailleResult {
  book_id: string
  title: string
  source: 'text' | 'summary'
}

/** Translate arbitrary Burmese or English text into Unicode Braille + embosser BRF. */
export function translateToBraille(
  text: string,
  language: AnswerLanguage,
  { contracted = false }: { contracted?: boolean } = {},
): Promise<BrailleResult> {
  return request<BrailleResult>('POST', '/api/braille/translate', {
    body: { text, language, contracted },
    timeoutMs: 30_000,
  })
}

/** Export a library book (or chapter / summary) as Unicode Braille + embosser BRF. */
export function getBookBraille(
  bookId: string,
  {
    chapter,
    source = 'text',
    contracted = false,
  }: { chapter?: string | null; source?: 'text' | 'summary'; contracted?: boolean } = {},
): Promise<BookBrailleResult> {
  const params = new URLSearchParams()
  if (chapter) params.set('chapter', chapter)
  params.set('source', source)
  if (contracted) params.set('contracted', 'true')
  return request<BookBrailleResult>('GET', `/api/braille/books/${bookId}?${params.toString()}`, {
    timeoutMs: 30_000,
  })
}

/** Trigger a local file download from generated Braille text (no extra round-trip). */
export function downloadBrailleFile(content: string, filename: string): void {
  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function safeBrailleFilename(title: string, ext: 'brf' | 'braille.txt'): string {
  const slug =
    title
      .replace(/[^A-Za-z0-9._-]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 48) || 'myetsi-braille'
  return `${slug}.${ext}`
}
