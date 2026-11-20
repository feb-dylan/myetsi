/**
 * Student accounts and saved history (Phase 7). Backend: app/api/auth.py and
 * app/api/students.py. The login is an httpOnly cookie, so this code never sees a token.
 */
import { ApiError, request, type SubjectId } from './api'
import type { TextbookSource } from './learningSession'

export type Language = 'my' | 'en'

export interface Account {
  id: string
  username: string
  display_name: string | null
  role: string
}

export interface Profile {
  grade: number | null
  default_subject: SubjectId | null
  preferred_language: Language
  /** Read answers aloud with MyanmarTTS. */
  speak_answers: boolean
  /** Short sounds when recording starts and stops. */
  sound_cues: boolean
  /** Save question and answer text (never audio). */
  save_history: boolean
}

export interface Student {
  user: Account
  profile: Profile
}

export type ProfileChanges = Partial<Profile> & { display_name?: string | null }

export interface ConversationSummary {
  id: string
  title: string
  subject: SubjectId | null
  created_at: string
  updated_at: string
  question_count: number
}

export interface SavedMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  spoken: boolean
  grounded: boolean | null
  sources: TextbookSource[]
  created_at: string
}

export interface ConversationDetail extends ConversationSummary {
  messages: SavedMessage[]
}

export interface StudySession {
  id: string
  grade: number | null
  subject: SubjectId | null
  started_at: string
  ended_at: string | null
  questions_asked: number
}

// --- sign up / in / out ---

export function register(body: {
  username: string
  password: string
  display_name?: string
}): Promise<{ user: Account }> {
  return request('POST', '/api/auth/register', { body })
}

export function login(body: { username: string; password: string }): Promise<{ user: Account }> {
  return request('POST', '/api/auth/login', { body })
}

export function logout(): Promise<void> {
  return request('POST', '/api/auth/logout')
}

/** The signed-in student, or null for guests. */
export async function getMe(): Promise<Student | null> {
  try {
    return await request<Student>('GET', '/api/students/me')
  } catch (error) {
    if (error instanceof ApiError && error.code === 'not_authenticated') return null
    throw error
  }
}

// --- profile ---

export function updateProfile(changes: ProfileChanges): Promise<Student> {
  return request('PUT', '/api/students/me', { body: changes })
}

export function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  return request('PUT', '/api/students/me/password', {
    body: { current_password: currentPassword, new_password: newPassword },
  })
}

export function deleteAccount(password: string): Promise<void> {
  return request('DELETE', '/api/students/me', { body: { password } })
}

export function deleteAllHistory(): Promise<void> {
  return request('DELETE', '/api/students/me/history')
}

// --- history ---

export function listConversations(
  limit = 20,
  offset = 0,
): Promise<{ conversations: ConversationSummary[]; total: number }> {
  return request('GET', `/api/conversations?limit=${limit}&offset=${offset}`)
}

export function getConversation(id: string): Promise<ConversationDetail> {
  return request('GET', `/api/conversations/${encodeURIComponent(id)}`)
}

export function deleteConversation(id: string): Promise<void> {
  return request('DELETE', `/api/conversations/${encodeURIComponent(id)}`)
}

export function listStudySessions(limit = 20): Promise<{ sessions: StudySession[] }> {
  return request('GET', `/api/learning-sessions?limit=${limit}`)
}
