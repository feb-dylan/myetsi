/**
 * A scriptable backend for page tests: routes are "METHOD /path" (query string ignored).
 * Unknown routes answer 404. Every request is recorded in `calls`.
 */
import { vi } from 'vitest'

import type { Student } from '../services/account'

export interface Reply {
  status: number
  body?: unknown
  headers?: Record<string, string>
}

type Route = Reply | ((body: unknown, url: string) => Reply)

export interface Call {
  method: string
  url: string
  body: unknown
}

export function jsonResponse({ status, body, headers }: Reply): Response {
  if (status === 204) return new Response(null, { status })
  return new Response(JSON.stringify(body ?? {}), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  })
}

export const error = (status: number, code: string, headers?: Record<string, string>): Reply => ({
  status,
  body: { detail: { code, message: code } },
  headers,
})

export function installFakeServer(routes: Record<string, Route>) {
  const calls: Call[] = []
  const fetchMock = vi.fn((url: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET'
    const body = typeof init.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined
    calls.push({ method, url, body })
    const route = routes[`${method} ${url.split('?')[0]}`]
    const reply = route
      ? typeof route === 'function'
        ? route(body, url)
        : route
      : error(404, 'not_found')
    return Promise.resolve(jsonResponse(reply))
  })
  vi.stubGlobal('fetch', fetchMock)
  return {
    calls,
    /** Requests made to "METHOD /path". */
    callsTo: (key: string) => calls.filter((c) => `${c.method} ${c.url.split('?')[0]}` === key),
    routes,
  }
}

export const STUDENT: Student = {
  user: { id: 'u1', username: 'aung_aung', display_name: 'မောင်အောင်', role: 'student' },
  profile: {
    grade: 12,
    default_subject: 'biology',
    preferred_language: 'my',
    speak_answers: true,
    sound_cues: true,
    save_history: true,
  },
}

export const ME_SIGNED_IN: Route = { status: 200, body: STUDENT }
export const ME_GUEST: Route = error(401, 'not_authenticated')
