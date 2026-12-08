import { request, type AnswerLanguage } from './api'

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

export function extractIntentFromText(text: string): ExtractedIntent | null {
  const normalized = text.trim().toLowerCase()
  if (!normalized) return null
  let best: ExtractedIntent | null = null
  for (const pattern of INTENT_PATTERNS) {
    const hits = pattern.keywords.filter((keyword) => normalized.includes(keyword)).length
    if (hits > 0 && (!best || hits > best.score)) {
      best = { action: pattern.action, target: pattern.target, score: hits }
    }
  }
  return best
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
