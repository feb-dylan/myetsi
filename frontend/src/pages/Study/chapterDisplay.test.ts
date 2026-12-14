import { describe, expect, it } from 'vitest'

import { chapterDisplayName } from './chapterDisplay'

describe('chapter display names', () => {
  it('shows Burmese names on a Burmese UI, English names on an English UI', () => {
    // Stored in English caps (Burmese Physics book) — the reported bug.
    const physics = 'CHAPTER 1: ROTATIONAL MOTION'
    expect(chapterDisplayName(physics, 'my')).toBe('အခန်း ၁။ လည်ပတ်ရွေ့လျားမှု')
    expect(chapterDisplayName(physics, 'en')).toBe('Chapter 1: Rotational Motion')
    // Stored Burmese (Biology) reverses the same way.
    const biology = 'အခန်း (၂) မော်လီကျူလာ ဇီဝဗေဒ'
    expect(chapterDisplayName(biology, 'my')).toBe(biology)
    expect(chapterDisplayName(biology, 'en')).toBe('Chapter 2: Molecular Biology')
    // English-subject chapters: Burmese display drops the English parenthetical.
    const englishSubject = 'အခန်း (၁) အမူအကျင့်ကောင်းများ (UNIT 1 GOOD MANNERS)'
    expect(chapterDisplayName(englishSubject, 'my')).toBe('အခန်း (၁) အမူအကျင့်ကောင်းများ')
    expect(chapterDisplayName(englishSubject, 'en')).toBe('Chapter 1: Good Manners')
  })

  it('falls back to the stored name for unmapped chapters and null', () => {
    expect(chapterDisplayName('1.1 Uniform Angular Acceleration', 'my')).toBeNull()
    expect(chapterDisplayName(null, 'my')).toBeNull()
    expect(chapterDisplayName('  Chapter 2 Molecular Biology  ', 'my')).toBe(
      'အခန်း (၂) မော်လီကျူလာ ဇီဝဗေဒ',
    )
  })
})
