import { describe, expect, it } from 'vitest'

import { bookDisplayTitle, bookTitleLang } from './bookDisplay'

describe('book display titles', () => {
  const physicsMy = 'ရူပဗေဒ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ)'
  const physicsEn = 'ရူပဗေဒ ဒွါဒသမတန်း (MyETSI သင်ခန်းစာ၊ အင်္ဂလိပ်)'

  it('shows Burmese titles on Burmese UI and English titles on English UI', () => {
    expect(bookDisplayTitle(physicsMy, 'my')).toBe(physicsMy)
    expect(bookDisplayTitle(physicsMy, 'en')).toBe('Physics Grade 12')
    expect(bookDisplayTitle(physicsEn, 'my')).toBe(physicsEn)
    expect(bookDisplayTitle(physicsEn, 'en')).toBe('Physics Grade 12 [English]')
    expect(bookTitleLang(physicsMy, 'my')).toBe('my')
    expect(bookTitleLang(physicsMy, 'en')).toBe('en')
  })

  it('falls back to the stored title (and its script language) when unmapped', () => {
    expect(bookDisplayTitle('Some Other Book', 'en')).toBe('Some Other Book')
    expect(bookTitleLang('Some Other Book', 'en')).toBe('en')
    expect(bookTitleLang('အခြားစာအုပ်', 'en')).toBe('my')
  })
})
