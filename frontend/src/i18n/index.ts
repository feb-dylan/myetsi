import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import { SITE_LANGUAGE_STORAGE_KEY } from '../services/preferences'
import en from './locales/en.json'
import my from './locales/my.json'

export const SUPPORTED_LANGUAGES = ['my', 'en'] as const
export type Language = (typeof SUPPORTED_LANGUAGES)[number]
export const DEFAULT_LANGUAGE: Language = 'my'

/** The language chosen last time on this device (guests have no account to remember it). */
function storedLanguage(): Language {
  try {
    const saved = window.localStorage.getItem(SITE_LANGUAGE_STORAGE_KEY)
    return saved === 'en' || saved === 'my' ? saved : DEFAULT_LANGUAGE
  } catch {
    return DEFAULT_LANGUAGE
  }
}

// Keep <html lang> in sync so screen readers pick the right voice/pronunciation.
i18n.on('languageChanged', (lng) => {
  document.documentElement.lang = lng
})

void i18n.use(initReactI18next).init({
  resources: { my: { translation: my }, en: { translation: en } },
  lng: storedLanguage(),
  fallbackLng: DEFAULT_LANGUAGE,
  supportedLngs: SUPPORTED_LANGUAGES,
  interpolation: { escapeValue: false }, // React already escapes output
  returnNull: false,
})

export default i18n
