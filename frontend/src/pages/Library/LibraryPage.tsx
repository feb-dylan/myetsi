import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { announce } from '../../accessibility/announcements'
import { usePageTitle } from '../../accessibility/usePageTitle'
import { useAuth } from '../../auth/authContext'
import { secondaryButton } from '../../components/AudioPlayer/AudioPlayer'
import { AccountLoading, SignInRequired } from '../../components/Auth/SignInRequired'
import { ConfirmButton } from '../../components/Form/ConfirmButton'
import { TextField } from '../../components/Form/TextField'
import { inputClass, primaryButton } from '../../components/Form/styles'
import { PageHeading } from '../../components/PageHeading/PageHeading'
import { ApiError, VISIBLE_SUBJECT_IDS, type SubjectId } from '../../services/api'
import { deleteBook, listBooks, prepareBook, uploadBook, type Book } from '../../services/library'

/** While a book is being prepared, check its progress this often. */
const POLL_MS = 10_000

function errorKey(err: unknown): string {
  const code = err instanceof ApiError ? err.code : 'server'
  const known = [
    'already_added',
    'zawgyi',
    'bad_encoding',
    'no_text',
    'bad_pdf',
    'bad_image',
    'ocr_unavailable',
    'ocr_failed',
    'unsupported_type',
    'too_large',
    'forbidden',
    'not_authenticated',
    'empty',
  ]
  return `library.errors.${known.includes(code) ? code : 'other'}`
}

/**
 * Helpers add books here (a sighted helper or teacher; students use the Study page).
 * After upload, summaries and quiz questions are made in the background; the list shows
 * the progress. Burmese or English is detected from the book's text.
 */
export function LibraryPage() {
  const { t } = useTranslation()
  usePageTitle(t('pages.library.title'))
  const auth = useAuth()

  return (
    <>
      <PageHeading>{t('pages.library.title')}</PageHeading>
      {auth.status === 'loading' && <AccountLoading />}
      {auth.status === 'guest' && <SignInRequired />}
      {auth.status === 'signedIn' && <LibraryManager />}
    </>
  )
}

function LibraryManager() {
  const { t } = useTranslation()
  const [books, setBooks] = useState<Book[] | null>(null)
  const [canManage, setCanManage] = useState<boolean | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [subject, setSubject] = useState<SubjectId>(VISIBLE_SUBJECT_IDS[0])
  const [uploading, setUploading] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const formErrorRef = useRef<HTMLParagraphElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const refresh = useCallback(async () => {
    try {
      const response = await listBooks()
      setBooks(response.books)
      setCanManage(response.can_manage)
    } catch {
      setBooks((prev) => prev ?? [])
    }
  }, [])

  // First load (the list then refreshes after every change, and while books are prepared).
  useEffect(() => {
    let cancelled = false
    listBooks()
      .then((response) => {
        if (cancelled) return
        setBooks(response.books)
        setCanManage(response.can_manage)
      })
      .catch(() => !cancelled && setBooks([]))
    return () => {
      cancelled = true
    }
  }, [])

  const working = books?.some((b) => b.status === 'queued' || b.status === 'working')
  useEffect(() => {
    if (!working) return
    const timer = window.setInterval(() => void refresh(), POLL_MS)
    return () => window.clearInterval(timer)
  }, [working, refresh])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (uploading) return
    const fail = (message: string) => {
      setFormError(message)
      window.setTimeout(() => formErrorRef.current?.focus(), 0)
    }
    if (!file) return fail(t('library.errors.noFile'))
    if (!title.trim()) return fail(t('library.errors.noTitle'))
    setUploading(true)
    setFormError(null)
    announce(t('library.uploading'))
    try {
      const book = await uploadBook(file, title.trim(), subject)
      announce(t('library.uploaded', { title: book.title }))
      setFile(null)
      setTitle('')
      if (fileRef.current) fileRef.current.value = ''
      await refresh()
    } catch (err) {
      fail(t(errorKey(err)))
    } finally {
      setUploading(false)
    }
  }

  async function remove(book: Book) {
    try {
      await deleteBook(book.id)
      announce(t('library.deleted', { title: book.title }))
      await refresh()
    } catch (err) {
      announce(t(errorKey(err)), 'assertive')
    }
  }

  async function prepare(book: Book) {
    try {
      await prepareBook(book.id)
      announce(t('library.preparing'))
      await refresh()
    } catch (err) {
      announce(t(errorKey(err)), 'assertive')
    }
  }

  if (canManage === false) {
    return <p className="mt-6 text-lg">{t('library.helpersOnly')}</p>
  }

  return (
    <>
      <p className="mt-2 text-lg">{t('library.intro')}</p>

      <section aria-labelledby="library-upload" className="mt-8">
        <h2 id="library-upload" className="text-2xl font-bold">
          {t('library.uploadTitle')}
        </h2>
        <form onSubmit={(e) => void submit(e)} noValidate className="mt-4 space-y-5">
          <p
            ref={formErrorRef}
            tabIndex={-1}
            className={formError ? 'text-lg font-bold text-red-800' : 'sr-only'}
          >
            {formError ?? ''}
          </p>
          <div>
            <label htmlFor="library-file" className="block text-lg font-bold">
              {t('library.file')}
            </label>
            <p id="library-file-hint" className="text-base">
              {t('library.fileHint')}
            </p>
            <input
              ref={fileRef}
              id="library-file"
              type="file"
              accept=".pdf,.txt,.md,.png,.jpg,.jpeg,.webp,application/pdf,text/plain,text/markdown,image/png,image/jpeg,image/webp"
              aria-describedby="library-file-hint"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              className={inputClass}
            />
          </div>
          <TextField
            id="library-title"
            label={t('library.bookTitle')}
            hint={t('library.bookTitleHint')}
            maxLength={300}
            value={title}
            onChange={(event) => setTitle(event.target.value)}
          />
          <div>
            <label htmlFor="library-subject" className="block text-lg font-bold">
              {t('tutor.subjectLabel')}
            </label>
            <select
              id="library-subject"
              value={subject}
              onChange={(event) => setSubject(event.target.value as SubjectId)}
              className={inputClass}
            >
              {VISIBLE_SUBJECT_IDS.map((id) => (
                <option key={id} value={id}>
                  {t(`tutor.subjects.${id}`)}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            aria-disabled={uploading}
            aria-busy={uploading}
            className={primaryButton}
          >
            {uploading ? t('library.uploading') : t('library.upload')}
          </button>
        </form>
      </section>

      <section aria-labelledby="library-books" className="mt-10">
        <h2 id="library-books" className="text-2xl font-bold">
          {t('library.booksTitle')}
        </h2>
        {books === null && <p className="mt-4 text-lg">{t('study.loadingBooks')}</p>}
        {books !== null && books.length === 0 && (
          <p className="mt-4 text-lg">{t('study.noBooks')}</p>
        )}
        <ul className="mt-4 space-y-4">
          {books?.map((book) => (
            <li key={book.id} className="rounded-lg border-2 border-gray-300 p-4">
              <h3 className="text-xl font-bold" lang={book.language}>
                {book.title}
              </h3>
              <p className="mt-1 text-base">
                {t(`tutor.languages.${book.language}`)} · {t(`tutor.subjects.${book.subject}`)}
              </p>
              <p className="mt-1 text-base" data-testid="book-status">
                {t(`library.status.${book.status}`, {
                  done: book.parts_ready,
                  total: book.parts_total,
                })}
              </p>
              <div className="mt-3 flex flex-wrap gap-3">
                {(book.status === 'none' ||
                  book.status === 'failed' ||
                  (book.status === 'ready' && book.parts_ready < book.parts_total)) && (
                  <button
                    type="button"
                    onClick={() => void prepare(book)}
                    className={secondaryButton}
                  >
                    {t('library.prepare')}
                  </button>
                )}
                <ConfirmButton
                  label={t('library.delete')}
                  question={t('library.deleteConfirm', { title: book.title })}
                  onConfirm={() => remove(book)}
                  confirmLabel={t('settings.confirmYes')}
                  cancelLabel={t('settings.cancel')}
                  cancelledMessage={t('settings.cancelled')}
                  busyLabel={t('settings.deleting')}
                />
              </div>
            </li>
          ))}
        </ul>
      </section>
    </>
  )
}
