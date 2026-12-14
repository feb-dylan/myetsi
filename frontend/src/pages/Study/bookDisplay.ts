/**
 * Display names for textbooks in the website language (user decision, 2026-12-14).
 *
 * Stored titles are Burmese for every book (see CLAUDE.md book-title rename), so an
 * English-UI student heard Burmese titles in the book picker. This map gives the
 * English display form of each known stored title; Burmese UI always shows the stored
 * title. Display-only: citations, API values and filenames keep the stored title.
 * Unknown titles fall back to the stored text.
 */
import type { UiLanguage } from './chapterDisplay'

const ENGLISH_TITLES: Record<string, string> = {
  'ဇီဝဗေဒ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ)': 'Biology Grade 12 (MyETSI Lessons)',
  'ဇီဝဗေဒ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ၊ အင်္ဂလိပ်)': 'Biology Grade 12 (MyETSI English edition)',
  'ဓာတုဗေဒ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ၊ အခန်း ၁–၂)': 'Chemistry Grade 12 (Chapters 1-2)',
  'ဓာတုဗေဒ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ၊ အခန်း ၁–၂၊ အင်္ဂလိပ်)':
    'Chemistry Grade 12 (Chapters 1-2) [English]',
  'အင်္ဂလိပ်စာ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ၊ ယူနစ် ၁–၄)': 'English Grade 12 (Units 1-4)',
  'သင်္ချာ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ၊ အခန်း ၁–၂)': 'Mathematics Grade 12 (Chapters 1-2)',
  'သင်္ချာ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ၊ အခန်း ၁–၂၊ အင်္ဂလိပ်)':
    'Mathematics Grade 12 (Chapters 1-2) [English]',
  'မြန်မာစာ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ၊ အခန်း ၁–၃)': 'Myanmar Grade 12 (Chapters 1-3)',
  'ရူပဗေဒ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ)': 'Physics Grade 12',
  'ရူပဗေဒ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ၊ အင်္ဂလိပ်)': 'Physics Grade 12 [English]',
}

/** The book title to show for this website language (stored title on Burmese UI). */
export function bookDisplayTitle(stored: string, language: UiLanguage): string {
  if (language === 'my') return stored
  return ENGLISH_TITLES[stored.trim()] ?? stored
}

/** lang attribute for the displayed title: follows the *displayed* text, not the book. */
export function bookTitleLang(stored: string, language: UiLanguage): string {
  if (language === 'my') return 'my'
  if (ENGLISH_TITLES[stored.trim()]) return 'en'
  return /[\u1000-\u109f]/.test(stored) ? 'my' : 'en'
}
