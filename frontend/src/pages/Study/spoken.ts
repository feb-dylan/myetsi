/**
 * Sentences spoken by the voice in summaries and quizzes. They follow the BOOK's language
 * (an English book is read in English even when the website is in Burmese), so they are
 * here rather than in the UI translations.
 */
import type { AnswerLanguage } from '../../services/api'

const MY_DIGITS = '၀၁၂၃၄၅၆၇၈၉'

function myNumber(n: number): string {
  return String(n).replace(/[0-9]/g, (d) => MY_DIGITS[Number(d)])
}

export const OPTION_LETTERS: Record<AnswerLanguage, readonly string[]> = {
  en: ['A', 'B', 'C', 'D'],
  my: ['က', 'ခ', 'ဂ', 'ဃ'],
}

export interface Phrases {
  summaryIntro: (title: string) => string
  quizIntro: string
  pages: (first: number | null, last: number | null) => string
  question: (n: number, total: number) => string
  option: (letter: string, text: string) => string
  correct: string
  wrong: (letter: string, option: string) => string
  seePage: (first: number, last: number | null) => string
  notUnderstood: string
  done: (score: number, total: number) => string
}

export const SPOKEN: Record<AnswerLanguage, Phrases> = {
  en: {
    summaryIntro: (title) => `Here is the summary of ${title}.`,
    quizIntro:
      'Quiz time. Listen to each question, then answer by voice, a letter key, or a button.',
    pages: (first, last) =>
      first === null
        ? ''
        : last === null || last === first
          ? `Page ${first}.`
          : `Pages ${first} to ${last}.`,
    question: (n, total) => `Question ${n} of ${total}.`,
    option: (letter, text) => `${letter}: ${text}.`,
    correct: 'Correct!',
    wrong: (letter, option) => `Not quite. The right answer is ${letter}: ${option}.`,
    seePage: (first, last) =>
      last === null || last === first
        ? `You can read more on page ${first}.`
        : `You can read more on pages ${first} to ${last}.`,
    notUnderstood: 'Sorry, I did not catch your answer. Say A, B, C or D, or choose a button.',
    done: (score, total) => `Quiz finished. You got ${score} out of ${total} right.`,
  },
  my: {
    summaryIntro: (title) => `${title}၏ အနှစ်ချုပ်ကို နားထောင်ပါ။`,
    quizIntro: 'စာမေးပွဲ စပါပြီ။ မေးခွန်းတိုင်းကို အသံ၊ စာလုံးခလုတ် သို့မဟုတ် ခလုတ်ဖြင့် ဖြေနိုင်ပါသည်။',
    pages: (first, last) =>
      first === null
        ? ''
        : last === null || last === first
          ? `စာမျက်နှာ ${myNumber(first)}။`
          : `စာမျက်နှာ ${myNumber(first)} မှ ${myNumber(last)} အထိ။`,
    question: (n, total) => `မေးခွန်း ${myNumber(total)} ခုအနက် ${myNumber(n)} ခုမြောက်။`,
    option: (letter, text) => `${letter}၊ ${text}။`,
    correct: 'မှန်ပါတယ်။',
    wrong: (letter, option) => `မှားပါတယ်။ အဖြေမှန်က ${letter}၊ ${option} ဖြစ်ပါတယ်။`,
    seePage: (first, last) =>
      last === null || last === first
        ? `စာမျက်နှာ ${myNumber(first)} တွင် ထပ်ဖတ်နိုင်ပါတယ်။`
        : `စာမျက်နှာ ${myNumber(first)} မှ ${myNumber(last)} အထိ ထပ်ဖတ်နိုင်ပါတယ်။`,
    notUnderstood: 'အဖြေကို နားမလည်ပါ။ က၊ ခ၊ ဂ၊ ဃ ဟု ပြောပါ သို့မဟုတ် ခလုတ်ကို ရွေးပါ။',
    done: (score, total) => `စာမေးပွဲ ပြီးပါပြီ။ ${myNumber(total)} ခုအနက် ${myNumber(score)} ခု မှန်ပါတယ်။`,
  },
}
