import { request, type AnswerLanguage, type SubjectId } from './api'

export type CommandAction =
  | 'navigate'
  | 'subject'
  | 'mode'
  | 'language'
  | 'study_action'
  | 'playback'
  | 'question'
  | 'quiz_control'

export interface VoiceCommandResult {
  recognized: boolean
  transcript: string
  action: CommandAction | null
  target: string | null
  confidence: number
  language: AnswerLanguage
}

export interface AppCommandEvent {
  action: CommandAction
  target: string
}

const APP_COMMAND_EVENT = 'myetsi:voice-command'

export async function sendVoiceCommandAudio(
  blob: Blob,
  language: AnswerLanguage = 'my',
): Promise<VoiceCommandResult> {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), 30_000)
  let response: Response
  try {
    response = await fetch(`/api/voice/command?language=${language}`, {
      method: 'POST',
      headers: { 'Content-Type': blob.type || 'application/octet-stream' },
      body: blob,
      credentials: 'include',
      signal: controller.signal,
    })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new Error('timeout')
    }
    throw err
  } finally {
    window.clearTimeout(timer)
  }
  if (!response.ok) {
    let code = 'transcription_failed'
    try {
      const body = (await response.json()) as { detail?: { code?: string } }
      if (body?.detail?.code) code = body.detail.code
    } catch {
      // ignore non-JSON body
    }
    throw new Error(code)
  }
  return (await response.json()) as VoiceCommandResult
}

export function matchVoiceCommandText(text: string): Promise<VoiceCommandResult> {
  return request<VoiceCommandResult>('POST', '/api/voice/command/match', {
    body: { text },
    timeoutMs: 15_000,
  })
}

export function dispatchAppCommand(detail: AppCommandEvent): void {
  window.dispatchEvent(new CustomEvent<AppCommandEvent>(APP_COMMAND_EVENT, { detail }))
}

export function subscribeAppCommands(handler: (event: AppCommandEvent) => void): () => void {
  const listener = (event: Event) => {
    const custom = event as CustomEvent<AppCommandEvent>
    if (custom.detail) handler(custom.detail)
  }
  window.addEventListener(APP_COMMAND_EVENT, listener)
  return () => window.removeEventListener(APP_COMMAND_EVENT, listener)
}

const VOICE_PROMPT_EVENT = 'myetsi:voice-prompt'

export interface VoicePromptDetail {
  /** Screen/live-region text, in the website UI language. */
  message: string
  /** Text actually spoken, in the student's study language (services/assistantSpeech).
   *  Falls back to `message` when omitted. */
  spoken?: string
  /** Keep listening after speaking (default true); false = speak only. */
  listenAfter?: boolean
}

/** Ask the global voice controller to speak a message (and optionally listen after). */
export function dispatchVoicePrompt(detail: VoicePromptDetail): void {
  window.dispatchEvent(new CustomEvent<VoicePromptDetail>(VOICE_PROMPT_EVENT, { detail }))
}

export function subscribeVoicePrompts(handler: (detail: VoicePromptDetail) => void): () => void {
  const listener = (event: Event) => {
    const custom = event as CustomEvent<VoicePromptDetail>
    if (custom.detail) handler(custom.detail)
  }
  window.addEventListener(VOICE_PROMPT_EVENT, listener)
  return () => window.removeEventListener(VOICE_PROMPT_EVENT, listener)
}

const QUIZ_ANSWER_EVENT = 'myetsi:quiz-answer'

/**
 * Offer unmatched spoken text to a mounted quiz runner as its answer.
 * Returns true when a runner was awaiting an answer and consumed it
 * (it calls preventDefault on the cancelable event).
 */
export function dispatchQuizAnswer(text: string): boolean {
  const event = new CustomEvent<string>(QUIZ_ANSWER_EVENT, { detail: text, cancelable: true })
  return !window.dispatchEvent(event)
}

export function subscribeQuizAnswers(
  handler: (text: string, event: CustomEvent<string>) => void,
): () => void {
  const listener = (event: Event) => {
    const custom = event as CustomEvent<string>
    if (custom.detail) handler(custom.detail, custom)
  }
  window.addEventListener(QUIZ_ANSWER_EVENT, listener)
  return () => window.removeEventListener(QUIZ_ANSWER_EVENT, listener)
}

// --- Long-text intent extraction (conversational mode) --------------------------------------
// In conversation mode the student speaks a full sentence ("I finished revising, show me my
// history"), so destinations/actions are detected by keyword presence rather than the strict
// command matcher. The best-scoring intent wins; ties keep the earlier (more specific) entry.

export interface ExtractedIntent {
  action: CommandAction
  target: string
  score: number
}

const INTENT_PATTERNS: Array<{ action: CommandAction; target: string; keywords: string[] }> = [
  {
    action: 'study_action',
    target: 'summarize',
    keywords: ['summarize', 'summary', 'အနှစ်ချုပ်', 'အကျဉ်းချုပ်'],
  },
  { action: 'study_action', target: 'quiz', keywords: ['quiz', 'စာမေးပွဲ', 'မေးခွန်းဖြေ'] },
  { action: 'playback', target: 'braille', keywords: ['braille', 'မျက်မမြင်', 'ဘရေ', 'ဘရိုင်း'] },
  {
    action: 'playback',
    target: 'logout',
    keywords: ['log out', 'sign out', 'leave account', 'အကောင့်ထွက်', 'ထွက်ရန်'],
  },
  {
    action: 'playback',
    target: 'photo_page',
    keywords: ['photo', 'camera', 'ဓာတ်ပုံ', 'စာမျက်နှာပုံ'],
  },
  { action: 'subject', target: 'biology', keywords: ['biology', 'ဇီဝဗေဒ', 'ဇီဝ'] },
  { action: 'subject', target: 'physics', keywords: ['physics', 'ရူပဗေဒ', 'ရူပ'] },
  { action: 'subject', target: 'chemistry', keywords: ['chemistry', 'ဓာတုဗေဒ', 'ဓာတု'] },
  {
    action: 'subject',
    target: 'mathematics',
    keywords: ['mathematics', 'maths', 'math', 'သင်္ချာ', 'သချာ'],
  },
  {
    action: 'subject',
    target: 'myanmar',
    keywords: ['myanmar subject', 'burmese subject', 'မြန်မာစာ', 'မြန်မာဘာသာ'],
  },
  { action: 'subject', target: 'english', keywords: ['english subject', 'အင်္ဂလိပ်စာ', 'အင်္ဂလိပ်ဘာသာ'] },
  { action: 'navigate', target: '/history', keywords: ['history', 'မှတ်တမ်း'] },
  { action: 'navigate', target: '/settings', keywords: ['settings', 'ဆက်တင်'] },
  { action: 'navigate', target: '/library', keywords: ['library', 'စာအုပ်တိုက်'] },
  { action: 'navigate', target: '/study', keywords: ['study', 'စာကြည့်ရန်', 'လေ့လာရန်'] },
  {
    action: 'navigate',
    target: '/learn',
    keywords: ['ask a question', 'ask the tutor', 'learning', 'မေးခွန်း', 'ဆရာ'],
  },
]

/**
 * Keyword match with letter boundaries for Latin words, so "photo" does not fire
 * inside "photosynthesis". Burmese keywords match as substrings.
 */
function keywordMatches(normalized: string, keyword: string): boolean {
  if ([...keyword].every((ch) => ch.charCodeAt(0) <= 127)) {
    return new RegExp(`(?<![a-z])${keyword.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?![a-z])`).test(
      normalized,
    )
  }
  return normalized.includes(keyword)
}

export function extractIntentFromText(text: string): ExtractedIntent | null {
  const normalized = text.trim().toLowerCase()
  if (!normalized) return null
  let best: ExtractedIntent | null = null
  for (const pattern of INTENT_PATTERNS) {
    const hits = pattern.keywords.filter((keyword) => keywordMatches(normalized, keyword)).length
    if (hits > 0 && (!best || hits > best.score)) {
      best = { action: pattern.action, target: pattern.target, score: hits }
    }
  }
  return best
}

export interface SessionChoice {
  subject?: SubjectId
  /** General knowledge (free mode) chosen instead of a textbook subject. */
  free?: boolean
  book?: boolean
  language?: AnswerLanguage
}

const SESSION_FREE_KEYWORDS = [
  'general knowledge',
  'knowledge',
  'free mode',
  'ask anything',
  'အထွေထွေ',
  'ဗဟုသုတ',
]
const SESSION_BOOK_KEYWORDS = ['book mode', 'textbook', 'from the textbook', 'ဖတ်စာအုပ်', 'စာအုပ်ထဲက']
const SESSION_ENGLISH_KEYWORDS = ['english', 'အင်္ဂလိပ်လို', 'အင်္ဂလိပ်ဘာသာ']
const SESSION_BURMESE_KEYWORDS = ['burmese', 'myanmar language', 'မြန်မာလို', 'မြန်မာဘာသာ']

/**
 * Pull the study-session choices (subject / general knowledge, book or free mode,
 * language) out of one long spoken sentence. Any slot may be missing; the caller
 * asks only for the missing ones.
 */
export function parseSessionChoice(text: string): SessionChoice {
  const normalized = text.trim().toLowerCase()
  const choice: SessionChoice = {}
  if (!normalized) return choice
  for (const pattern of INTENT_PATTERNS) {
    if (pattern.action !== 'subject') continue
    if (pattern.keywords.some((keyword) => normalized.includes(keyword))) {
      choice.subject = pattern.target as SubjectId
      break
    }
  }
  if (SESSION_FREE_KEYWORDS.some((keyword) => normalized.includes(keyword))) choice.free = true
  if (SESSION_BOOK_KEYWORDS.some((keyword) => normalized.includes(keyword))) choice.book = true
  const english = SESSION_ENGLISH_KEYWORDS.some((keyword) => normalized.includes(keyword))
  const burmese = SESSION_BURMESE_KEYWORDS.some((keyword) => normalized.includes(keyword))
  if (english && !burmese) choice.language = 'en'
  else if (burmese && !english) choice.language = 'my'
  return choice
}

/** Does this look like a question for the tutor rather than a command? */
export function looksLikeQuestion(text: string): boolean {
  return /[?？]|\bwhat\b|\bwhy\b|\bhow\b|\bcan you\b|\bexplain\b|\btell me\b|လား|ဘာလဲ|ဘယ်လို|ရှင်းပြ|ပြောပြပါ/.test(
    text.trim().toLowerCase(),
  )
}

// --- Page-registered commands ---------------------------------------------------------------
// Pages register their own voice commands while mounted (e.g. the quiz runner's Next/Exit);
// the global voice controller checks the registry before its built-in handling, so a page
// command always wins over a global one with the same action+target.

export interface RegisteredVoiceCommand {
  action: CommandAction
  target: string
  /** Return true when the command was handled. */
  handler: () => boolean
  /** Ask the student to say "yes" before running (new conversation, leaving a quiz, …). */
  destructive?: boolean
}

const registry: RegisteredVoiceCommand[] = []

export function registerVoiceCommand(command: RegisteredVoiceCommand): () => void {
  registry.push(command)
  return () => {
    const index = registry.indexOf(command)
    if (index >= 0) registry.splice(index, 1)
  }
}

/** The most recently registered command for this action+target, if any. */
export function findRegisteredVoiceCommand(
  action: CommandAction,
  target: string,
): RegisteredVoiceCommand | undefined {
  for (let i = registry.length - 1; i >= 0; i--) {
    if (registry[i].action === action && registry[i].target === target) return registry[i]
  }
  return undefined
}

/** Run the registered handler for this action+target. Returns true when handled. */
export function runRegisteredVoiceCommand(action: CommandAction, target: string): boolean {
  return findRegisteredVoiceCommand(action, target)?.handler() ?? false
}
