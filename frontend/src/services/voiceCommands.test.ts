import { describe, expect, it } from 'vitest'

import {
  dispatchQuizAnswer,
  extractIntentFromText,
  looksLikeQuestion,
  parseSessionChoice,
  subscribeQuizAnswers,
} from './voiceCommands'

describe('extractIntentFromText (conversational long sentences)', () => {
  it('finds the destination inside a long English sentence', () => {
    expect(extractIntentFromText('I finished revising, please show my history and scores')).toEqual(
      { action: 'navigate', target: '/history', score: 1 },
    )
    expect(
      extractIntentFromText('I have a biology exam tomorrow, can you summarize the cell chapter'),
    ).toMatchObject({ action: 'study_action', target: 'summarize' })
    expect(extractIntentFromText('I want to revise biology today')).toMatchObject({
      action: 'subject',
      target: 'biology',
    })
    expect(extractIntentFromText('please get the braille file for this chapter')).toMatchObject({
      action: 'playback',
      target: 'braille',
    })
  })

  it('finds the destination inside a long Burmese sentence', () => {
    expect(extractIntentFromText('လေ့လာပြီးပြီဆိုတော့ အခုမှတ်တမ်းနဲ့ ရမှတ်တွေ ပြန်စစ်ချင်တယ်')).toMatchObject({
      action: 'navigate',
      target: '/history',
    })
    expect(extractIntentFromText('ဆဲလ်တွေအကြောင်း သိချင်လို့ ဇီဝဗေဒဘက်ကို သွားချင်တယ်')).toMatchObject({
      action: 'subject',
      target: 'biology',
    })
  })

  it('finds log out and photo intents', () => {
    expect(extractIntentFromText('please log out now')).toMatchObject({
      action: 'playback',
      target: 'logout',
    })
    expect(extractIntentFromText('I want to take a photo of the page')).toMatchObject({
      action: 'playback',
      target: 'photo_page',
    })
  })

  it('returns null when no destination or action is named', () => {
    expect(extractIntentFromText('the weather is nice today')).toBeNull()
    expect(extractIntentFromText('မနေ့က မိုးရွာခဲ့ပါတယ်')).toBeNull()
    expect(extractIntentFromText('   ')).toBeNull()
  })
})

describe('parseSessionChoice (စကားဝိုင်း setup)', () => {
  it('reads subject and language from one long sentence', () => {
    expect(parseSessionChoice('I want to learn Physics in English')).toEqual({
      subject: 'physics',
      language: 'en',
    })
    expect(parseSessionChoice('ဇီဝဗေဒကို မြန်မာလို လေ့လာချင်တယ်')).toEqual({
      subject: 'biology',
      language: 'my',
    })
  })

  it('reads general knowledge as free mode', () => {
    expect(parseSessionChoice('general knowledge in Burmese please')).toEqual({
      free: true,
      language: 'my',
    })
  })

  it('leaves missing slots undefined', () => {
    expect(parseSessionChoice('Physics')).toEqual({ subject: 'physics' })
    expect(parseSessionChoice('English please')).toEqual({ language: 'en' })
    expect(parseSessionChoice('the weather is nice today')).toEqual({})
  })
})

describe('quiz answers via the big button', () => {
  it('is consumed only when a runner prevents the default', () => {
    expect(dispatchQuizAnswer('B')).toBe(false)
    const seen: string[] = []
    const unsubscribe = subscribeQuizAnswers((text, event) => {
      seen.push(text)
      event.preventDefault()
    })
    expect(dispatchQuizAnswer('Thymine')).toBe(true)
    expect(seen).toEqual(['Thymine'])
    unsubscribe()
    expect(dispatchQuizAnswer('B')).toBe(false)
  })
})

describe('looksLikeQuestion', () => {
  it('recognizes questions in both languages', () => {
    expect(looksLikeQuestion('what is photosynthesis')).toBe(true)
    expect(looksLikeQuestion('ဆဲလ်ဆိုတာဘာလဲ')).toBe(true)
    expect(looksLikeQuestion('show my history')).toBe(false)
    expect(looksLikeQuestion('မှတ်တမ်းပြပါ')).toBe(false)
  })
})
