import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router'

import { announce } from '../../accessibility/announcements'
import { SHORTCUTS, useKeyboardShortcuts } from '../../accessibility/keyboard'
import { pageIntroKey, setGuideEnabled } from '../../accessibility/spokenGuide'
import { useGuideEnabled } from '../../hooks/useSpokenGuide'
import { speakGuide, stopGuideVoice, type GuideLanguage } from '../../services/guideVoice'

/**
 * Footer controls for the spoken guidance: hear the page again after reading it, and turn
 * the guidance off for students who use a screen reader (two voices would overlap).
 * Both are ordinary controls, so keyboard and screen-reader users can reach them too.
 */
export function GuideBar() {
  const { t, i18n } = useTranslation()
  const { pathname } = useLocation()
  const enabled = useGuideEnabled()
  const language: GuideLanguage = i18n.language === 'en' ? 'en' : 'my'

  const repeat = useCallback(() => {
    speakGuide(t(pageIntroKey(pathname)), language)
  }, [language, pathname, t])

  useKeyboardShortcuts([{ code: 'KeyI', modifiers: 'alt+shift', handler: repeat }])

  function changeEnabled(next: boolean) {
    setGuideEnabled(next)
    if (!next) stopGuideVoice()
    announce(t(next ? 'guide.on' : 'guide.off'))
  }

  return (
    <footer className="border-t-2 border-blue-100 bg-white">
      <div className="mx-auto flex w-full max-w-2xl flex-col gap-4 px-6 py-5">
        <p className="text-lg font-bold">{t('guide.title')}</p>
        <button
          type="button"
          onClick={repeat}
          aria-keyshortcuts={SHORTCUTS.guide}
          className="touch-target inline-flex items-center self-start rounded-lg border-2 border-blue-800 bg-white px-4 py-2 text-lg font-bold text-blue-900 hover:bg-blue-50"
        >
          {t('guide.repeat')}
        </button>
        <div className="flex items-start gap-3">
          <input
            id="spoken-guide"
            type="checkbox"
            checked={enabled}
            onChange={(event) => changeEnabled(event.target.checked)}
            aria-describedby="spoken-guide-hint"
            className="mt-1 h-6 w-6 shrink-0"
          />
          <div>
            <label htmlFor="spoken-guide" className="text-lg font-bold">
              {t('guide.toggle')}
            </label>
            <p id="spoken-guide-hint" className="text-base">
              {t('guide.repeatHint')}
            </p>
          </div>
        </div>
      </div>
    </footer>
  )
}
