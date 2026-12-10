import { describe, expect, it } from 'vitest'

import { ASSISTANT_PHRASES, assistantLanguageName, assistantSubjectName } from './assistantSpeech'

describe('assistantSpeech (spoken prompts follow the study language)', () => {
  it('greets in the phrase language', () => {
    expect(ASSISTANT_PHRASES.en.intro('friend')).toContain('Hey friend')
    expect(ASSISTANT_PHRASES.my.intro('သူငယ်ချင်း')).toContain('ဟေး သူငယ်ချင်း')
    expect(ASSISTANT_PHRASES.en.guestName).toBe('friend')
    expect(ASSISTANT_PHRASES.my.guestName).toBe('သူငယ်ချင်း')
  })

  it('has no Latin words in the Burmese phrases (the Burmese voice cannot say them)', () => {
    const my = ASSISTANT_PHRASES.my
    const texts = [
      my.intro('သူငယ်ချင်း'),
      my.askBoth,
      my.askSubject,
      my.askLanguage('ဇီဝဗေဒ'),
      my.ready('ဇီဝဗေဒ', 'အင်္ဂလိပ်'),
      my.postAnswer,
      my.photoGuide,
      my.helpSpoken,
      my.notUnderstood,
    ]
    for (const text of texts) expect(text).not.toMatch(/[A-Za-z]/)
  })

  it('names subjects and languages in the phrase language', () => {
    expect(assistantSubjectName('en', 'biology')).toBe('Biology')
    expect(assistantSubjectName('my', 'biology')).toBe('ဇီဝဗေဒ')
    expect(assistantSubjectName('en', 'free')).toBe('general knowledge')
    expect(assistantLanguageName('en', 'my')).toBe('Burmese')
    expect(assistantLanguageName('my', 'en')).toBe('အင်္ဂလိပ်')
    expect(ASSISTANT_PHRASES.en.ready('Physics', 'English')).toContain('study Physics in English')
  })
})
