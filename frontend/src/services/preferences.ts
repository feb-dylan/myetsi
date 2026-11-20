/**
 * Per-device preferences in localStorage. For signed-in students the account profile is the
 * source of truth: when it loads (or Settings are saved) its values are written here, so the
 * learning page starts with them.
 */
import type { SubjectId } from './api'
import type { Profile } from './account'

export const SUBJECT_STORAGE_KEY = 'myetsi.subject'
export const SPEAK_STORAGE_KEY = 'myetsi.speakAnswers'

export function readStorage(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

export function writeStorage(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    // Not critical: the preference applies to this visit only.
  }
}

export function rememberSubject(subject: SubjectId): void {
  writeStorage(SUBJECT_STORAGE_KEY, subject)
}

export function rememberSpeak(speak: boolean): void {
  writeStorage(SPEAK_STORAGE_KEY, String(speak))
}

/** Copy the account's preferences to this device. */
export function rememberProfile(profile: Profile): void {
  if (profile.default_subject) rememberSubject(profile.default_subject)
  rememberSpeak(profile.speak_answers)
}
