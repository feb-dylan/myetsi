import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError, transcribeAudio } from './api'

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
