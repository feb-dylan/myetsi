/**
 * Display names for textbook chapters in the website language (user decision, 2026-12-14).
 *
 * Chapter names are stored exactly as parsed from each book at ingest, so a Burmese book
 * can carry English chapter titles (e.g. the Physics book's "CHAPTER 1: ROTATIONAL
 * MOTION"). A blind student on a Burmese UI then hears English in the chapter picker.
 * This map only changes what the picker *shows/speaks*: the stored value (used for
 * summaries, quizzes and citations) is untouched, and unmapped chapters fall back to the
 * stored name. Maths section headings are not mapped yet (fallback applies).
 *
 * Translations need native-speaker review.
 */
export type UiLanguage = 'my' | 'en'

const CHAPTER_NAMES: Record<string, { my: string; en: string }> = {
  // Physics (Burmese book stored in English caps; English book Ch.3 title case)
  'CHAPTER 1: ROTATIONAL MOTION': {
    my: 'အခန်း ၁။ လည်ပတ်ရွေ့လျားမှု',
    en: 'Chapter 1: Rotational Motion',
  },
  'CHAPTER 2: FORCES IN CIRCULAR MOTION': {
    my: 'အခန်း ၂။ စက်ဝိုင်းရွေ့လျားမှုတွင် သက်ရောက်သောအားများ',
    en: 'Chapter 2: Forces in Circular Motion',
  },
  'CHAPTER 3: FLUID DYNAMICS': {
    my: 'အခန်း ၃။ အရည်များ၏ ဒိုင်နမစ်',
    en: 'Chapter 3: Fluid Dynamics',
  },
  'Chapter 3: Fluid Dynamics': {
    my: 'အခန်း ၃။ အရည်များ၏ ဒိုင်နမစ်',
    en: 'Chapter 3: Fluid Dynamics',
  },
  // Chemistry
  'CHAPTER 1: CHEMICAL BONDING AND INTERMOLECULAR FORCES': {
    my: 'အခန်း ၁။ ဓာတုနှောင်ကြိုးများနှင့် မော်လီကျူးကြား ဆွဲအားများ',
    en: 'Chapter 1: Chemical Bonding and Intermolecular Forces',
  },
  'CHAPTER 2: ENERGY CHANGES IN CHEMICAL REACTIONS': {
    my: 'အခန်း ၂။ ဓာတုဓာတ်ပြုမှုများရှိ စွမ်းအင်ပြောင်းလဲမှုများ',
    en: 'Chapter 2: Energy Changes in Chemical Reactions',
  },
  'Chapter 1: Chemical Bonding and Intermolecular Forces': {
    my: 'အခန်း ၁။ ဓာတုနှောင်ကြိုးများနှင့် မော်လီကျူးကြား ဆွဲအားများ',
    en: 'Chapter 1: Chemical Bonding and Intermolecular Forces',
  },
  'Chapter 2: Energy Changes in Chemical Reactions': {
    my: 'အခန်း ၂။ ဓာတုဓာတ်ပြုမှုများရှိ စွမ်းအင်ပြောင်းလဲမှုများ',
    en: 'Chapter 2: Energy Changes in Chemical Reactions',
  },
  // Biology (both editions)
  'အခန်း (၁) ဇီဝဗေဒမိတ်ဆက်': {
    my: 'အခန်း (၁) ဇီဝဗေဒမိတ်ဆက်',
    en: 'Chapter 1: Introduction to Biology',
  },
  'အခန်း (၂) မော်လီကျူလာ ဇီဝဗေဒ': {
    my: 'အခန်း (၂) မော်လီကျူလာ ဇီဝဗေဒ',
    en: 'Chapter 2: Molecular Biology',
  },
  'Chapter 1 Introduction to Biology': {
    my: 'အခန်း (၁) ဇီဝဗေဒမိတ်ဆက်',
    en: 'Chapter 1: Introduction to Biology',
  },
  'Chapter 2 Molecular Biology': {
    my: 'အခန်း (၂) မော်လီကျူလာ ဇီဝဗေဒ',
    en: 'Chapter 2: Molecular Biology',
  },
  // Myanmar subject
  'အခန်း (၁) စကားပြောရာတွင် ပါဝင်သော မွမ်းမံသံများ': {
    my: 'အခန်း (၁) စကားပြောရာတွင် ပါဝင်သော မွမ်းမံသံများ',
    en: 'Chapter 1: Embellished Sounds in Speaking',
  },
  'အခန်း (၂) အပြောအဆိုဆိုင်ရာ နည်းလမ်းများ': {
    my: 'အခန်း (၂) အပြောအဆိုဆိုင်ရာ နည်းလမ်းများ',
    en: 'Chapter 2: Methods of Speaking',
  },
  'အခန်း (၃) အပြောအဆိုဆိုင်ရာ ပရိယာယ်များ': {
    my: 'အခန်း (၃) အပြောအဆိုဆိုင်ရာ ပရိယာယ်များ',
    en: 'Chapter 3: Devices of Speaking',
  },
  // English subject (stored bilingual; Burmese display drops the English parenthetical)
  'အခန်း (၁) အမူအကျင့်ကောင်းများ (UNIT 1 GOOD MANNERS)': {
    my: 'အခန်း (၁) အမူအကျင့်ကောင်းများ',
    en: 'Chapter 1: Good Manners',
  },
  'အခန်း (၂) ပျော်ရွှင်မှု၏ သော့ချက်များ (UNIT 2 KEY TO HAPPINESS)': {
    my: 'အခန်း (၂) ပျော်ရွှင်မှု၏ သော့ချက်များ',
    en: 'Chapter 2: Key to Happiness',
  },
  'အခန်း (၃) အာဟာရနှင့် ကျန်းမာရေး (UNIT 3 DIET AND NUTRITION)': {
    my: 'အခန်း (၃) အာဟာရနှင့် ကျန်းမာရေး',
    en: 'Chapter 3: Diet and Nutrition',
  },
  'အခန်း (၄) စိတ်ခံစားမှုဆိုင်ရာ ကျန်းမာရေး (UNIT 4 EMOTIONAL WELL-BEING)': {
    my: 'အခန်း (၄) စိတ်ခံစားမှုဆိုင်ရာ ကျန်းမာရေး',
    en: 'Chapter 4: Emotional Well-Being',
  },
}

/** The chapter name to show in the picker for this website language, or null to fall back. */
export function chapterDisplayName(stored: string | null, language: UiLanguage): string | null {
  if (!stored) return null
  return CHAPTER_NAMES[stored.trim()]?.[language] ?? null
}
