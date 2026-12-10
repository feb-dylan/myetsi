/**
 * Sentences the voice assistant SPEAKS. They follow the student's study/answer language
 * (the Burmese/English choice on the Learning page, also used for voice-command
 * recognition), NOT the website UI language — so a student studying in English hears
 * English prompts even on a Burmese website, and vice versa. Screen text and live-region
 * announcements still come from i18n in the UI language; pages send both via
 * `dispatchVoicePrompt({ message, spoken })`.
 *
 * Spoken feedback never echoes the student's words back: a transcript in the other
 * language would be read by the wrong voice and come out as noise.
 *
 * Burmese strings need native-speaker review.
 */
import type { AnswerLanguage, StudyMode, SubjectId } from './api'

export interface AssistantPhrases {
  guestName: string
  intro: (name: string) => string
  askBoth: string
  askSubject: string
  askLanguage: (subject: string) => string
  ready: (subject: string, language: string) => string
  postAnswer: string
  photoGuide: string
  // Voice-command feedback (spoken; the screen copy lives in i18n `voiceCommands.*`).
  executed: string
  navigating: string
  openingStudy: string
  subjectChosen: (subject: string) => string
  modeChanged: (mode: StudyMode) => string
  languageChanged: (language: AnswerLanguage) => string
  helpSpoken: string
  confirmPrompt: string
  confirmCancelled: string
  confirmed: string
  clarifyPrompt: string
  notUnderstood: string
}

const SUBJECT_NAMES: Record<AnswerLanguage, Record<SubjectId, string>> = {
  en: {
    myanmar: 'Myanmar',
    english: 'English',
    mathematics: 'Mathematics',
    physics: 'Physics',
    chemistry: 'Chemistry',
    biology: 'Biology',
  },
  my: {
    myanmar: 'မြန်မာစာ',
    english: 'အင်္ဂလိပ်စာ',
    mathematics: 'သင်္ချာ',
    physics: 'ရူပဗေဒ',
    chemistry: 'ဓာတုဗေဒ',
    biology: 'ဇီဝဗေဒ',
  },
}

const GENERAL_KNOWLEDGE: Record<AnswerLanguage, string> = {
  en: 'general knowledge',
  my: 'အထွေထွေဗဟုသုတ',
}

const LANGUAGE_NAMES: Record<AnswerLanguage, Record<AnswerLanguage, string>> = {
  en: { my: 'Burmese', en: 'English' },
  my: { my: 'မြန်မာ', en: 'အင်္ဂလိပ်' },
}

/** Spoken subject name ('free' = general knowledge) in the phrase language. */
export function assistantSubjectName(
  lang: AnswerLanguage,
  subject: SubjectId | 'free' | null,
): string {
  if (subject === 'free' || subject === null) return GENERAL_KNOWLEDGE[lang]
  return SUBJECT_NAMES[lang][subject]
}

/** Spoken name of an answer language, phrased in `lang`. */
export function assistantLanguageName(lang: AnswerLanguage, language: AnswerLanguage): string {
  return LANGUAGE_NAMES[lang][language]
}

export const ASSISTANT_PHRASES: Record<AnswerLanguage, AssistantPhrases> = {
  en: {
    guestName: 'friend',
    intro: (name) =>
      `Hey ${name}! I'm your AI assistant. Six subjects plus general knowledge — which one, and Burmese or English? Tell me in one sentence, or tap the mic.`,
    askBoth:
      'Which subject would you like — Myanmar, English, Mathematics, Physics, Chemistry, Biology, or general knowledge? And which language — Burmese or English?',
    askSubject:
      'Which subject would you like — Myanmar, English, Mathematics, Physics, Chemistry, Biology, or general knowledge?',
    askLanguage: (subject) => `Great, we'll learn ${subject}. Which language — Burmese or English?`,
    ready: (subject, language) =>
      `Great! We'll study ${subject} in ${language}. What would you like to ask?`,
    postAnswer:
      "That's the answer. Next: a new question, Braille, photo, a new conversation, or another page?",
    photoGuide:
      'Point the camera at the textbook page and choose the photo — a helper can hold the camera. Then say Explain to ask about it, or Copy to put the text in the question box.',
    executed: 'Done.',
    navigating: 'Opening that page.',
    openingStudy: 'Opening the Study page.',
    subjectChosen: (subject) => `Switched to ${subject}.`,
    modeChanged: (mode) =>
      mode === 'book'
        ? 'Answers now come from the textbook.'
        : 'Answers now come from general knowledge.',
    languageChanged: (language) =>
      language === 'en'
        ? 'Questions and answers are now in English. Speak or type in English.'
        : 'Questions and answers are now in Burmese.',
    helpSpoken:
      'You can say a subject like Biology, or say Summarize, Quiz, History, Settings, Pause, Replay, Stop, or Braille.',
    confirmPrompt: 'Say yes to confirm, or anything else to cancel.',
    confirmCancelled: 'Cancelled.',
    confirmed: 'Confirmed.',
    clarifyPrompt:
      'Where would you like to go — history, study, settings, braille, or ask a question?',
    notUnderstood: 'I did not recognize that command. Open the Command list to see examples.',
  },
  my: {
    guestName: 'သူငယ်ချင်း',
    intro: (name) =>
      `ဟေး ${name}! ကျွန်ုပ်သည် ဉာဏ်ရည်တု လက်ထောက် ဖြစ်ပါသည်။ ဘာသာရပ် ခြောက် ခုနှင့် အထွေထွေဗဟုသုတတို့တွင် မည်သည်ကို လေ့လာလိုပါသလဲ၊ မြန်မာလို သို့မဟုတ် အင်္ဂလိပ်လိုပါသလဲ။ စကားတစ်ခွန်းဖြင့် ပြောပါ၊ သို့မဟုတ် မိုက်ခရိုဖုန်းကို နှိပ်ပါ။`,
    askBoth:
      'မည်သည့်ဘာသာရပ်ကို လေ့လာလိုပါသလဲ- မြန်မာစာ၊ အင်္ဂလိပ်စာ၊ သင်္ချာ၊ ရူပဗေဒ၊ ဓာတုဗေဒ၊ ဇီဝဗေဒ သို့မဟုတ် အထွေထွေဗဟုသုတ။ မည်သည့်ဘာသာစကားဖြင့်- မြန်မာ သို့မဟုတ် အင်္ဂလိပ်?',
    askSubject:
      'မည်သည့်ဘာသာရပ်ကို လေ့လာလိုပါသလဲ- မြန်မာစာ၊ အင်္ဂလိပ်စာ၊ သင်္ချာ၊ ရူပဗေဒ၊ ဓာတုဗေဒ၊ ဇီဝဗေဒ သို့မဟုတ် အထွေထွေဗဟုသုတ။',
    askLanguage: (subject) =>
      `ကောင်းပါပြီ၊ ${subject} ကို လေ့လာကြပါမည်။ မည်သည့်ဘာသာစကားဖြင့်- မြန်မာ သို့မဟုတ် အင်္ဂလိပ်?`,
    ready: (subject, language) =>
      `ကောင်းပါပြီ! ${subject} ကို ${language} ဖြင့် လေ့လာကြပါမည်။ မည်သည်ကို မေးလိုပါသလဲ။`,
    postAnswer:
      'ထိုအဖြေကို ရပါပြီ။ နောက်ဘာလုပ်မလဲ- မေးခွန်းအသစ်၊ မျက်မမြင်စာ၊ ဓာတ်ပုံ၊ စကားဝိုင်းအသစ် သို့မဟုတ် အခြားစာမျက်နှာ?',
    photoGuide:
      'စာမျက်နှာကို ကင်မရာဖြင့် ရိုက်ပြီး ဓာတ်ပုံကို ရွေးပါ- အကူအညီပေးသူက ကင်မရာကို ကိုင်ပေးနိုင်ပါသည်။ ပြီးနောက် ရှင်းပြရန် ရှင်းပြဟု ပြောပါ၊ သို့မဟုတ် စာသားကို မေးခွန်းသေတ္တာထဲ ထည့်ရန် ကူးယူဟု ပြောပါ။',
    executed: 'လုပ်ဆောင်ပြီးပါပြီ။',
    navigating: 'ထိုစာမျက်နှာကို ဖွင့်နေပါသည်။',
    openingStudy: 'လေ့ကျင့်ရေး စာမျက်နှာကို ဖွင့်နေပါသည်။',
    subjectChosen: (subject) => `${subject} ဘာသာရပ်သို့ ပြောင်းလိုက်ပါပြီ။`,
    modeChanged: (mode) =>
      mode === 'book' ? 'အဖြေများကို ဖတ်စာအုပ်မှ ရှာ၍ ဖြေပါမည်။' : 'အဖြေများကို အထွေထွေဗဟုသုတဖြင့် ဖြေပါမည်။',
    languageChanged: (language) =>
      language === 'en'
        ? 'မေးခွန်းနှင့် အဖြေများကို အင်္ဂလိပ်ဘာသာဖြင့် ပြောပါမည်။ ပြောပါ သို့မဟုတ် ရိုက်ပါ။'
        : 'မေးခွန်းနှင့် အဖြေများကို မြန်မာဘာသာဖြင့် ပြောပါမည်။',
    helpSpoken:
      'ဇီဝဗေဒ ကဲ့သို့ ဘာသာရပ်အမည်များ၊ သို့မဟုတ် အနှစ်ချုပ်၊ စာမေးပွဲ၊ မှတ်တမ်း၊ ဆက်တင်၊ ခဏရပ်၊ ပြန်ဖွင့်၊ ရပ်၊ မျက်မမြင်စာ ဟု ပြောနိုင်ပါသည်။',
    confirmPrompt: 'အတည်ပြုရန် ဟုတ်ကဲ့ ဟု ပြောပါ၊ မဟုတ်ပါက အခြားစကား ပြောပါ။',
    confirmCancelled: 'ပယ်ဖျက်လိုက်ပါပြီ။',
    confirmed: 'အတည်ပြုပြီးပါပြီ။',
    clarifyPrompt: 'ဘယ်ကိုသွားချင်ပါသလဲ- မှတ်တမ်း၊ လေ့လာရန်၊ ဆက်တင်၊ မျက်မမြင်စာ သို့မဟုတ် မေးခွန်း?',
    notUnderstood: 'မိန့်စကားကို နားမလည်ပါ။ ဥပမာများကို မိန့်စာရင်းတွင် ကြည့်နိုင်ပါသည်။',
  },
}
