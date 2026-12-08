/**
 * A fake MyETSI backend inside the browser: REST via page.route, the learning session via
 * page.routeWebSocket. Answers are instant and fixed; nothing leaves the machine.
 */
import { readFileSync } from 'node:fs'

import type { Page, Route } from '@playwright/test'

const my = JSON.parse(
  readFileSync(new URL('../src/i18n/locales/my.json', import.meta.url), 'utf8'),
) as Record<string, unknown>

/** The Burmese UI text for a key (no interpolation). */
export function t(key: string): string {
  const value = key
    .split('.')
    .reduce<unknown>((node, part) => (node as Record<string, unknown>)?.[part], my)
  if (typeof value !== 'string') throw new Error(`missing translation: ${key}`)
  return value
}

export const ANSWER = 'အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်းသည် အပင်များ နေရောင်ခြည်ဖြင့် အစာ ထုတ်လုပ်ခြင်း ဖြစ်ပါသည်။'

const STUDENT = {
  user: { id: 'u1', username: 'test_student', display_name: 'မောင်စမ်း', role: 'student' },
  profile: {
    grade: 12,
    default_subject: 'biology',
    preferred_language: 'my',
    speak_answers: false,
    sound_cues: true,
    save_history: true,
  },
}

const CONVERSATION = {
  id: 'c1',
  title: 'အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ။',
  subject: 'biology',
  created_at: '2026-11-20T02:00:00Z',
  updated_at: '2026-11-20T02:30:00Z',
  question_count: 1,
}

const DETAIL = {
  ...CONVERSATION,
  messages: [
    {
      id: 'm1',
      role: 'user',
      content: CONVERSATION.title,
      spoken: true,
      grounded: null,
      sources: [],
      created_at: '2026-11-20T02:00:00Z',
    },
    {
      id: 'm2',
      role: 'assistant',
      content: ANSWER,
      spoken: false,
      grounded: true,
      sources: [{ textbook: 'ဇီဝဗေဒ', chapter: 'အခန်း ၂', page: 3 }],
      created_at: '2026-11-20T02:00:05Z',
    },
  ],
}

const SESSION = {
  id: 's1',
  grade: 12,
  subject: 'biology',
  started_at: '2026-11-20T02:00:00Z',
  ended_at: '2026-11-20T02:20:00Z',
  questions_asked: 1,
}

const SAMPLE_BOOK = {
  id: 'b1',
  title: 'ဇီဝဗေဒ ဖတ်စာအုပ်',
  grade: 12,
  subject: 'biology',
  language: 'my',
  status: 'ready',
  parts_total: 1,
  parts_ready: 1,
  chapters: [{ name: 'အခန်း ၁', parts: 1, parts_ready: 1, questions: 1 }],
}

const err = (code: string) => ({ detail: { code, message: code } })

export interface FakeState {
  signedIn: boolean
  questions: string[]
}

export async function fakeBackend(page: Page, { signedIn = false } = {}): Promise<FakeState> {
  const state: FakeState = { signedIn, questions: [] }

  await page.route('**/api/**', (route: Route) => {
    const request = route.request()
    const key = `${request.method()} ${new URL(request.url()).pathname}`
    const json = (status: number, body: unknown) =>
      route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
    switch (key) {
      case 'GET /api/students/me':
        return state.signedIn ? json(200, STUDENT) : json(401, err('not_authenticated'))
      case 'POST /api/auth/register':
      case 'POST /api/auth/login':
        state.signedIn = true
        return json(key.endsWith('register') ? 201 : 200, { user: STUDENT.user })
      case 'POST /api/auth/logout':
        state.signedIn = false
        return route.fulfill({ status: 204 })
      case 'PUT /api/students/me':
        return json(200, {
          ...STUDENT,
          profile: { ...STUDENT.profile, ...(request.postDataJSON() as object) },
        })
      case 'DELETE /api/students/me/history':
      case 'DELETE /api/conversations/c1':
        return route.fulfill({ status: 204 })
      case 'GET /api/conversations':
        return json(200, { conversations: [CONVERSATION], total: 1 })
      case 'GET /api/conversations/c1':
        return json(200, DETAIL)
      case 'GET /api/learning-sessions':
        return json(200, { sessions: [SESSION] })
      case 'GET /api/progress':
        return json(200, { saving: state.signedIn, books: [], quiz_attempts: [] })
      case 'GET /api/library/books':
        return json(200, { books: [SAMPLE_BOOK], can_manage: false })
      case 'POST /api/ocr/extract':
        return json(200, {
          text: 'ဆဲလ်သည် သက်ရှိတို့၏ အခြေခံ ဖြစ်သည်။',
          language: 'my',
          processing_ms: 1200,
          engine: 'tesseract',
        })
      case 'POST /api/braille/translate':
        return json(200, {
          unicode: '⠁⠃⠉',
          brf: 'ABC',
          language: 'my',
          contracted: false,
          pages: 1,
        })
      case 'POST /api/voice/command':
      case 'POST /api/voice/command/match':
        return json(200, {
          recognized: true,
          action: 'navigate',
          target: '/study',
          transcript: 'study',
          confidence: 1,
        })
      default:
        return json(404, err('not_found'))
    }
  })

  await page.routeWebSocket('**/ws/learning-session', (ws) => {
    const send = (message: object) => ws.send(JSON.stringify(message))
    ws.onMessage((raw) => {
      if (typeof raw !== 'string') return
      const message = JSON.parse(raw) as Record<string, unknown>
      switch (message.type) {
        case 'start':
          return send({
            type: 'ready',
            session_id: 'e2e',
            asr: true,
            tts: true,
            tutor: true,
            signed_in: state.signedIn,
            saving: state.signedIn,
            conversation_id: (message.conversation_id as string | undefined) ?? null,
          })
        case 'ping':
          return send({ type: 'pong' })
        case 'set_subject':
          return send({ type: 'subject', subject: message.subject })
        case 'set_speak':
          return send({ type: 'speak', speak: message.speak })
        case 'ask_text': {
          const turn = message.turn as number
          state.questions.push(String(message.question))
          send({ type: 'status', turn, stage: 'thinking' })
          send({
            type: 'answer',
            turn,
            answer: ANSWER,
            truncated: false,
            grounded: false,
            sources: [],
            segments: 0,
          })
          if (state.signedIn) send({ type: 'saved', turn, conversation_id: 'c1' })
          return send({ type: 'done', turn })
        }
      }
    })
  })
  return state
}
