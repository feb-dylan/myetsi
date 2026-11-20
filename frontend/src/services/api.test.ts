import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError, askTutor, transcribeAudio } from './api'

const blob = new Blob([new Uint8Array([0x1a, 0x45, 0xdf, 0xa3])], {
  type: 'audio/webm;codecs=opus',
})

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const RESULT = {
  text: 'ဓာတ်ပုံ',
  syllables: ['ဓာတ်', 'ပုံ'],
  language: 'my',
  status: 'completed',
  duration_seconds: 1.5,
  processing_ms: 120,
  engine: 'freococo/freococo-myanmar_asr',
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('transcribeAudio', () => {
  it('POSTs the raw blob with its content type and returns the transcript', async () => {
    const fetchMock = vi.fn(() => Promise.resolve(jsonResponse(200, RESULT)))
    vi.stubGlobal('fetch', fetchMock)

    await expect(transcribeAudio(blob)).resolves.toEqual(RESULT)

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/speech/transcribe')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(blob)
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('audio/webm;codecs=opus')
  })

  it.each([
    'too_large',
    'empty',
    'unsupported_type',
    'content_mismatch',
    'decode_failed',
    'too_long',
    'too_short',
    'no_speech',
    'asr_unavailable',
    'transcription_failed',
  ])('maps backend error code %s', async (code) => {
    vi.stubGlobal('fetch', () => Promise.resolve(jsonResponse(422, { detail: { code } })))
    await expect(transcribeAudio(blob)).rejects.toMatchObject({ name: 'ApiError', code })
  })

  it('maps unknown or non-JSON errors to "server"', async () => {
    vi.stubGlobal('fetch', () => Promise.resolve(new Response('<h1>502</h1>', { status: 502 })))
    await expect(transcribeAudio(blob)).rejects.toMatchObject({ code: 'server' })
  })

  it('maps fetch failures to "network"', async () => {
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('Failed to fetch')))
    const error = await transcribeAudio(blob).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).code).toBe('network')
  })

  it('maps a timeout to "timeout"', async () => {
    vi.stubGlobal(
      'fetch',
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) => {
          init.signal?.addEventListener('abort', () => reject(new DOMException('', 'AbortError')))
        }),
    )
    await expect(transcribeAudio(blob, { timeoutMs: 10 })).rejects.toMatchObject({
      code: 'timeout',
    })
  })
})

describe('askTutor', () => {
  const REQUEST = {
    question: 'ရေ ဆိုတာ ဘာလဲ။',
    grade: 12 as const,
    subject: 'chemistry' as const,
    conversation_id: 'c1',
    history: [],
  }
  const ANSWER = {
    answer: 'ရေသည် အရည် ဖြစ်ပါတယ်။',
    status: 'completed',
    conversation_id: 'c1',
    grounded: false,
    sources: [],
    truncated: false,
    model: 'm',
    latency_ms: 5,
    prompt_version: 'v',
  }

  it('POSTs JSON to /api/ai/ask and returns the answer', async () => {
    const fetchMock = vi.fn(() => Promise.resolve(jsonResponse(200, ANSWER)))
    vi.stubGlobal('fetch', fetchMock)

    await expect(askTutor(REQUEST)).resolves.toEqual(ANSWER)

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/ai/ask')
    expect(init.method).toBe('POST')
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/json')
    expect(JSON.parse(init.body as string)).toEqual(REQUEST)
  })

  it.each(['llm_unavailable', 'llm_timeout', 'question_too_long', 'invalid_request'])(
    'maps backend code %s',
    async (code) => {
      vi.stubGlobal('fetch', () =>
        Promise.resolve(jsonResponse(503, { detail: { code, message: 'x' } })),
      )
      await expect(askTutor(REQUEST)).rejects.toMatchObject({ code })
    },
  )

  it('reads Retry-After on 429', async () => {
    vi.stubGlobal('fetch', () =>
      Promise.resolve(
        new Response(JSON.stringify({ detail: { code: 'rate_limited', message: 'x' } }), {
          status: 429,
          headers: { 'Content-Type': 'application/json', 'Retry-After': '12' },
        }),
      ),
    )
    await expect(askTutor(REQUEST)).rejects.toMatchObject({
      code: 'rate_limited',
      retryAfterSeconds: 12,
    })
  })

  it('rejects with aborted when cancelled', async () => {
    vi.stubGlobal(
      'fetch',
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) =>
          init.signal?.addEventListener('abort', () => reject(new DOMException('', 'AbortError'))),
        ),
    )
    const controller = new AbortController()
    const pending = askTutor(REQUEST, { signal: controller.signal })
    controller.abort()
    await expect(pending).rejects.toMatchObject({ code: 'aborted' })
  })

  it('rejects with timeout when the server is too slow', async () => {
    vi.stubGlobal(
      'fetch',
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) =>
          init.signal?.addEventListener('abort', () => reject(new DOMException('', 'AbortError'))),
        ),
    )
    await expect(askTutor(REQUEST, { timeoutMs: 10 })).rejects.toMatchObject({ code: 'timeout' })
  })

  it('treats a reply without an answer as a server error', async () => {
    vi.stubGlobal('fetch', () => Promise.resolve(jsonResponse(200, { text: 'not a tutor reply' })))
    await expect(askTutor(REQUEST)).rejects.toBeInstanceOf(ApiError)
    await expect(askTutor(REQUEST)).rejects.toMatchObject({ code: 'server' })
  })
})
