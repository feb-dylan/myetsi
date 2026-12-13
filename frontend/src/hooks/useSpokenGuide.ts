import { useEffect, useRef, useSyncExternalStore } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router'

import {
  describeChange,
  describeFocus,
  guideEnabled,
  pageIntroKey,
  subscribeGuideSetting,
} from '../accessibility/spokenGuide'
import { speakGuide, stopGuideVoice, type GuideLanguage } from '../services/guideVoice'

/** Wait this long before describing a control, so fast Tab presses do not queue phrases.
 * 600 ms (raised from 250 ms, 2026-12-13): quick tab-throughs and back-and-forth
 * Shift+Tab visits shorter than this stay silent instead of clipping fast voice blips;
 * a settled stop still speaks promptly, and uncached Burmese synthesis takes seconds anyway. */
const FOCUS_DELAY_MS = 600
/** After a choice changes, the focus announcement would repeat it: stay quiet this long. */
const AFTER_CHANGE_MS = 600
/** Let the router move focus to the new page heading first. */
const PAGE_INTRO_DELAY_MS = 350

export function useGuideEnabled(): boolean {
  return useSyncExternalStore(subscribeGuideSetting, guideEnabled, guideEnabled)
}

/**
 * Global spoken guidance, mounted once by the layout: page introductions and a short
 * description of every control that receives focus. Escape stops it.
 */
export function useSpokenGuide(): void {
  const { t, i18n } = useTranslation()
  const { pathname } = useLocation()
  const enabled = useGuideEnabled()
  const language: GuideLanguage = i18n.language === 'en' ? 'en' : 'my'

  // Timers and event handlers read the latest translation function and language.
  const latest = useRef({ t, language })
  useEffect(() => {
    latest.current = { t, language }
  })

  useEffect(() => {
    if (!enabled) {
      stopGuideVoice()
      return
    }
    let focusTimer: number | undefined
    let changedAt = Number.NEGATIVE_INFINITY

    const speak = (text: string | null) => {
      if (text) speakGuide(text, latest.current.language)
    }

    const onFocusIn = (event: FocusEvent) => {
      const element = event.target
      if (!(element instanceof Element)) return
      window.clearTimeout(focusTimer)
      focusTimer = window.setTimeout(() => {
        if (performance.now() - changedAt < AFTER_CHANGE_MS) return
        speak(describeFocus(element, latest.current.t, latest.current.language))
      }, FOCUS_DELAY_MS)
    }

    const onChange = (event: Event) => {
      const element = event.target
      if (!(element instanceof Element)) return
      const text = describeChange(element, latest.current.t)
      if (!text) return
      changedAt = performance.now()
      window.clearTimeout(focusTimer)
      speak(text)
    }

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') stopGuideVoice()
    }

    document.addEventListener('focusin', onFocusIn)
    document.addEventListener('change', onChange)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      window.clearTimeout(focusTimer)
      document.removeEventListener('focusin', onFocusIn)
      document.removeEventListener('change', onChange)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [enabled])

  // A new page: introduce it in the website language.
  useEffect(() => {
    if (!enabled) return
    const timer = window.setTimeout(() => {
      speakGuide(t(pageIntroKey(pathname)), language)
    }, PAGE_INTRO_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [enabled, language, pathname, t])
}
