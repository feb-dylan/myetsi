/**
 * Study progress & quiz score persistence ("continue where you stopped").
 *
 * Signed-in students store progress and quiz attempts in SQLite via `/api/progress`.
 * Guests get an in-tab `sessionStorage` fallback so refreshing or switching pages still
 * lets them resume where they stopped without storing anything permanently on a shared device.
 */

import { request, type AnswerLanguage } from './api'
import type { QuizQuestion } from './library'

export interface BookProgress {
  book_id: string
  book_title: string
  subject: string | null
  language: AnswerLanguage
  chapter: string | null
  last_activity: 'summary' | 'quiz'
  summary_part_index: number
  summary_total_parts: number
  summary_completed: boolean
  quiz_best_score: number | null
  quiz_last_score: number | null
  quiz_total: number | null
  quiz_attempt_count: number
  active_attempt_id: string | null
  active_attempt_index: number | null
  active_attempt_score: number | null
  active_attempt_total: number | null
  updated_at: string
}

export interface QuizAttempt {
  id: string
  book_id: string
  book_title: string
  subject: string | null
  language: AnswerLanguage
  chapter: string | null
  current_index: number
  score: number
  total: number
  started_at: string
  finished_at: string | null
  updated_at: string
}

export interface ProgressOverview {
  saving: boolean
  books: BookProgress[]
  quiz_attempts: QuizAttempt[]
}

export interface SummaryProgressResponse {
  saved: boolean
  progress: BookProgress | null
}

export interface StartQuizAttemptResponse {
  saved: boolean
  attempt: QuizAttempt | null
  progress: BookProgress | null
}

export interface UpdateQuizAttemptResponse {
  attempt: QuizAttempt
  progress: BookProgress | null
}

export interface ResumeQuizResponse {
  attempt: QuizAttempt
  questions: QuizQuestion[]
}

export function getProgressOverview(): Promise<ProgressOverview> {
  return request<ProgressOverview>('GET', '/api/progress')
}

export function saveSummaryProgress(input: {
  bookId: string
  chapter: string | null
  partIndex: number
  totalParts: number
  completed: boolean
}): Promise<SummaryProgressResponse> {
  return request<SummaryProgressResponse>('PUT', '/api/progress/summary', {
    body: {
      book_id: input.bookId,
      chapter: input.chapter,
      part_index: input.partIndex,
      total_parts: input.totalParts,
      completed: input.completed,
    },
  })
}

export function startQuizAttempt(input: {
  bookId: string
  chapter: string | null
  questionIds: string[]
}): Promise<StartQuizAttemptResponse> {
  return request<StartQuizAttemptResponse>('POST', '/api/progress/quiz/start', {
    body: {
      book_id: input.bookId,
      chapter: input.chapter,
      question_ids: input.questionIds,
    },
  })
}

export function updateQuizAttempt(
  attemptId: string,
  input: { currentIndex: number; score: number; finished: boolean },
): Promise<UpdateQuizAttemptResponse> {
  return request<UpdateQuizAttemptResponse>('POST', `/api/progress/quiz/${attemptId}/update`, {
    body: {
      current_index: input.currentIndex,
      score: input.score,
      finished: input.finished,
    },
  })
}

export function resumeQuizAttempt(attemptId: string): Promise<ResumeQuizResponse> {
  return request<ResumeQuizResponse>('GET', `/api/progress/quiz/${attemptId}/resume`)
}

// --- Guest sessionStorage fallback ----------------------------------------------------------

export const GUEST_PROGRESS_KEY = 'myetsi.studyProgress.v1'

interface GuestStore {
  books: Record<string, BookProgress>
  activeQuiz?: {
    attemptId: string
    bookId: string
    questions: QuizQuestion[]
  }
}

function readGuestStore(): GuestStore {
  try {
    const raw = window.sessionStorage.getItem(GUEST_PROGRESS_KEY)
    if (!raw) return { books: {} }
    const parsed = JSON.parse(raw) as Partial<GuestStore>
    return {
      books: parsed.books && typeof parsed.books === 'object' ? parsed.books : {},
      activeQuiz: parsed.activeQuiz,
    }
  } catch {
    return { books: {} }
  }
}

function writeGuestStore(store: GuestStore): void {
  try {
    window.sessionStorage.setItem(GUEST_PROGRESS_KEY, JSON.stringify(store))
  } catch {
    // Session storage unavailable or full.
  }
}

export function listGuestProgress(): BookProgress[] {
  const store = readGuestStore()
  return Object.values(store.books).sort((a, b) => b.updated_at.localeCompare(a.updated_at))
}

export function saveGuestSummaryProgress(input: {
  bookId: string
  bookTitle: string
  subject: string | null
  language: AnswerLanguage
  chapter: string | null
  partIndex: number
  totalParts: number
  completed: boolean
}): BookProgress {
  const store = readGuestStore()
  const existing = store.books[input.bookId]
  const now = new Date().toISOString()
  const next: BookProgress = {
    book_id: input.bookId,
    book_title: input.bookTitle,
    subject: input.subject,
    language: input.language,
    chapter: input.chapter,
    last_activity: 'summary',
    summary_part_index: input.partIndex,
    summary_total_parts: input.totalParts,
    summary_completed: Boolean(existing?.summary_completed || input.completed),
    quiz_best_score: existing?.quiz_best_score ?? null,
    quiz_last_score: existing?.quiz_last_score ?? null,
    quiz_total: existing?.quiz_total ?? null,
    quiz_attempt_count: existing?.quiz_attempt_count ?? 0,
    active_attempt_id: existing?.active_attempt_id ?? null,
    active_attempt_index: existing?.active_attempt_index ?? null,
    active_attempt_score: existing?.active_attempt_score ?? null,
    active_attempt_total: existing?.active_attempt_total ?? null,
    updated_at: now,
  }
  store.books[input.bookId] = next
  writeGuestStore(store)
  return next
}

export function startGuestQuizAttempt(input: {
  bookId: string
  bookTitle: string
  subject: string | null
  language: AnswerLanguage
  chapter: string | null
  questions: QuizQuestion[]
}): { attemptId: string; progress: BookProgress } {
  const store = readGuestStore()
  const existing = store.books[input.bookId]
  const now = new Date().toISOString()
  const attemptId = `guest-${Date.now()}`
  const next: BookProgress = {
    book_id: input.bookId,
    book_title: input.bookTitle,
    subject: input.subject,
    language: input.language,
    chapter: input.chapter,
    last_activity: 'quiz',
    summary_part_index: existing?.summary_part_index ?? 0,
    summary_total_parts: existing?.summary_total_parts ?? 0,
    summary_completed: existing?.summary_completed ?? false,
    quiz_best_score: existing?.quiz_best_score ?? null,
    quiz_last_score: existing?.quiz_last_score ?? null,
    quiz_total: existing?.quiz_total ?? null,
    quiz_attempt_count: existing?.quiz_attempt_count ?? 0,
    active_attempt_id: attemptId,
    active_attempt_index: 0,
    active_attempt_score: 0,
    active_attempt_total: input.questions.length,
    updated_at: now,
  }
  store.books[input.bookId] = next
  store.activeQuiz = { attemptId, bookId: input.bookId, questions: input.questions }
  writeGuestStore(store)
  return { attemptId, progress: next }
}

export function updateGuestQuizProgress(input: {
  bookId: string
  currentIndex: number
  score: number
  total: number
  finished: boolean
}): BookProgress | null {
  const store = readGuestStore()
  const existing = store.books[input.bookId]
  if (!existing) return null
  const now = new Date().toISOString()
  const next: BookProgress = {
    ...existing,
    last_activity: 'quiz',
    active_attempt_id: input.finished ? null : existing.active_attempt_id,
    active_attempt_index: input.finished ? null : input.currentIndex,
    active_attempt_score: input.finished ? null : input.score,
    active_attempt_total: input.finished ? null : input.total,
    quiz_last_score: input.finished ? input.score : existing.quiz_last_score,
    quiz_total: input.finished ? input.total : existing.quiz_total,
    quiz_best_score: input.finished
      ? Math.max(existing.quiz_best_score ?? 0, input.score)
      : existing.quiz_best_score,
    quiz_attempt_count: input.finished
      ? existing.quiz_attempt_count + 1
      : existing.quiz_attempt_count,
    updated_at: now,
  }
  store.books[input.bookId] = next
  if (input.finished) store.activeQuiz = undefined
  writeGuestStore(store)
  return next
}

export function loadGuestActiveQuiz(bookId: string): {
  questions: QuizQuestion[]
  index: number
  score: number
} | null {
  const store = readGuestStore()
  const entry = store.books[bookId]
  if (
    !entry ||
    !store.activeQuiz ||
    store.activeQuiz.bookId !== bookId ||
    entry.active_attempt_index === null
  ) {
    return null
  }
  return {
    questions: store.activeQuiz.questions,
    index: entry.active_attempt_index,
    score: entry.active_attempt_score ?? 0,
  }
}
