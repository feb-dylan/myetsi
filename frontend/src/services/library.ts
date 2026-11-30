/** Library API: books, their summaries and quizzes (helpers upload and delete books). */
import { postFile, request, type AnswerLanguage, type SubjectId } from './api'

export type StudyStatus = 'none' | 'queued' | 'working' | 'ready' | 'failed'

export interface Chapter {
  name: string | null
  parts: number
  parts_ready: number
  questions: number
}

export interface Book {
  id: string
  title: string
  grade: number
  subject: SubjectId
  language: AnswerLanguage
  status: StudyStatus
  parts_total: number
  parts_ready: number
  chapters: Chapter[]
}

export interface BooksResponse {
  books: Book[]
  /** The signed-in account is a helper (may upload and delete books). */
  can_manage: boolean
}

export interface SummaryPart {
  id: string
  chapter: string | null
  first_page: number | null
  last_page: number | null
  summary: string
  /** The summary in short pieces for the voice. */
  segments: string[]
}

export interface SummaryResponse {
  book_id: string
  title: string
  language: AnswerLanguage
  parts: SummaryPart[]
}

export interface QuizQuestion {
  id: string
  question: string
  options: string[]
  page: number | null
}

export interface QuizResponse {
  book_id: string
  title: string
  language: AnswerLanguage
  questions: QuizQuestion[]
}

export interface AnswerResult {
  understood: boolean
  chosen_index: number | null
  correct: boolean | null
  correct_index: number | null
  correct_option: string | null
  explanation: string | null
  /** The question comes from pages page..last_page of the book. */
  page: number | null
  last_page: number | null
}

function chapterQuery(chapter: string | null): string {
  return chapter === null ? '' : `chapter=${encodeURIComponent(chapter)}`
}

export function listBooks(grade = 12, subject?: SubjectId): Promise<BooksResponse> {
  const query = `grade=${grade}` + (subject ? `&subject=${subject}` : '')
  return request<BooksResponse>('GET', `/api/library/books?${query}`)
}

export function getSummary(bookId: string, chapter: string | null): Promise<SummaryResponse> {
  return request<SummaryResponse>(
    'GET',
    `/api/library/books/${bookId}/summary?${chapterQuery(chapter)}`,
  )
}

export function getQuiz(bookId: string, chapter: string | null, count = 5): Promise<QuizResponse> {
  const query = [chapterQuery(chapter), `count=${count}`].filter(Boolean).join('&')
  return request<QuizResponse>('GET', `/api/library/books/${bookId}/quiz?${query}`)
}

export function answerQuestion(
  questionId: string,
  answer: { index: number } | { text: string },
): Promise<AnswerResult> {
  return request<AnswerResult>('POST', `/api/library/quiz/${questionId}/answer`, { body: answer })
}

export function uploadBook(file: File, title: string, subject: SubjectId): Promise<Book> {
  const query = `title=${encodeURIComponent(title)}&subject=${subject}`
  return postFile<Book>(`/api/library/books?${query}`, file)
}

export function prepareBook(bookId: string): Promise<void> {
  return request<void>('POST', `/api/library/books/${bookId}/prepare`)
}

export function deleteBook(bookId: string): Promise<void> {
  return request<void>('DELETE', `/api/library/books/${bookId}`)
}
