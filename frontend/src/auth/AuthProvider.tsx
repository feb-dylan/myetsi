import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'

import { setSoundCuesEnabled } from '../accessibility/soundCues'
import i18n, { DEFAULT_LANGUAGE } from '../i18n'
import { getMe, logout, type Student } from '../services/account'
import { clearConversation } from '../services/conversationStore'
import { rememberProfile, SITE_LANGUAGE_STORAGE_KEY, writeStorage } from '../services/preferences'
import { AuthContext, type AuthStatus, type AuthValue } from './authContext'

function applyLanguage(language: string) {
  if (i18n.language !== language) void i18n.changeLanguage(language)
}

/**
 * Knows whether a student is signed in. Accounts are optional: until the check finishes, and
 * whenever the server cannot be reached, the app simply works as a guest.
 *
 * The student's profile is applied to this device: website language, sound cues, and the
 * learning page's default subject and "speak answers" setting.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<{ status: AuthStatus; student: Student | null }>({
    status: 'loading',
    student: null,
  })

  const apply = useCallback((student: Student | null) => {
    if (student) {
      setSoundCuesEnabled(student.profile.sound_cues)
      rememberProfile(student.profile)
      applyLanguage(student.profile.preferred_language)
      writeStorage(SITE_LANGUAGE_STORAGE_KEY, student.profile.preferred_language)
      setState({ status: 'signedIn', student })
    } else {
      setSoundCuesEnabled(true)
      setState({ status: 'guest', student: null })
    }
  }, [])

  const refresh = useCallback(async () => {
    try {
      const student = await getMe()
      apply(student)
      return student
    } catch {
      // Server unreachable or accounts down: carry on as a guest.
      apply(null)
      return null
    }
  }, [apply])

  const forget = useCallback(() => {
    clearConversation()
    apply(null)
    applyLanguage(DEFAULT_LANGUAGE)
    writeStorage(SITE_LANGUAGE_STORAGE_KEY, DEFAULT_LANGUAGE)
  }, [apply])

  const signOut = useCallback(async () => {
    try {
      await logout()
    } catch {
      // Even if the server is unreachable, forget everything in this tab.
    }
    forget()
  }, [forget])

  // First check: who is signed in? (Errors mean "guest".)
  useEffect(() => {
    let active = true
    getMe().then(
      (student) => active && apply(student),
      () => active && apply(null),
    )
    return () => {
      active = false
    }
  }, [apply])

  const value = useMemo<AuthValue>(
    () => ({ ...state, refresh, update: apply, signOut, forget }),
    [state, refresh, apply, signOut, forget],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
