import { createContext, useContext } from 'react'

import type { Student } from '../services/account'

/** 'loading' until the first check with the server finishes. */
export type AuthStatus = 'loading' | 'guest' | 'signedIn'

export interface AuthValue {
  status: AuthStatus
  student: Student | null
  /** Ask the server who is signed in (after login or registration). */
  refresh: () => Promise<Student | null>
  /** Use a student the server just returned (after saving settings). */
  update: (student: Student) => void
  /** Sign out on the server and forget this student's data in this tab. */
  signOut: () => Promise<void>
  /** Forget the student here only (account deleted, or signed out elsewhere). */
  forget: () => void
}

export const AuthContext = createContext<AuthValue | null>(null)

export function useAuth(): AuthValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside <AuthProvider>')
  return value
}

/** The name to greet a student with. */
export function displayName(student: Student): string {
  return student.user.display_name || student.user.username
}
