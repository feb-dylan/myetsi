import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { FakeWebSocket, READY } from '../test/fakeWebSocket'
import {
  LearningSessionClient,
  PING_INTERVAL_MS,
  RECONNECT_DELAYS_MS,
  sessionUrl,
  type ServerMessage,
} from './learningSession'

const START = {
  grade: 12 as const,
  subject: 'biology' as const,
  speak: true,
  language: 'my' as const,
  mode: 'book' as const,
  history: [],
}

function makeClient() {
  const onMessage = vi.fn<(m: ServerMessage, audio?: Blob) => void>()
  const onDisconnect = vi.fn()
  const client = new LearningSessionClient(
    { onMessage, onDisconnect },
    () => START,
    (url) => new FakeWebSocket(url) as unknown as WebSocket,
    'ws://test/ws/learning-session',
  )
  return { client, onMessage, onDisconnect }
}

beforeEach(() => {
  FakeWebSocket.instances = []
  vi.stubGlobal('WebSocket', FakeWebSocket)
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('LearningSessionClient', () => {
  it('sends start on open and passes messages on', () => {
    const { client, onMessage } = makeClient()
    client.connect()
    const ws = FakeWebSocket.last()
    ws.open()
    expect(ws.messages()[0]).toEqual({ type: 'start', ...START })
    ws.receive(READY)
    expect(onMessage).toHaveBeenCalledWith(READY)
    expect(client.isOpen).toBe(true)
  })

  it('pairs each audio message with the binary frame that follows', () => {
    const { client, onMessage } = makeClient()
    client.connect()
    const ws = FakeWebSocket.last()
    ws.open()
    const meta = { type: 'audio', turn: 1, index: 0, total: 1, duration: 1 }
    ws.receive(meta)
    expect(onMessage).not.toHaveBeenCalled()
    ws.receiveBinary(new Blob([new Uint8Array([1, 2])]))
    const [message, audio] = onMessage.mock.calls[0]
    expect(message).toEqual(meta)
    expect(audio).toBeInstanceOf(Blob)
    expect(audio?.type).toBe('audio/wav')
  })

  it('ignores a binary frame without an audio message and invalid JSON', () => {
    const { client, onMessage } = makeClient()
    client.connect()
    const ws = FakeWebSocket.last()
    ws.open()
    ws.receiveBinary(new Blob([new Uint8Array([1])]))
    ws.onmessage?.({ data: '{not json' })
    expect(onMessage).not.toHaveBeenCalled()
  })

  it('sendAudio sends ask_audio then the recording', () => {
    const { client } = makeClient()
    client.connect()
    const ws = FakeWebSocket.last()
    ws.open()
    const blob = new Blob([new Uint8Array([1])], { type: 'audio/webm;codecs=opus' })
    expect(client.sendAudio(3, blob)).toBe(true)
    expect(ws.lastMessage()).toEqual({ type: 'ask_audio', mime: 'audio/webm;codecs=opus', turn: 3 })
    expect(ws.sent.at(-1)).toBe(blob)
  })

  it('send returns false while not connected', () => {
    const { client } = makeClient()
    client.connect()
    expect(client.send({ type: 'ping' })).toBe(false)
  })

  it('reconnects with back-off and resets it after ready', () => {
    vi.useFakeTimers()
    const { client, onDisconnect } = makeClient()
    client.connect()
    FakeWebSocket.last().open()
    FakeWebSocket.last().drop()
    expect(onDisconnect).toHaveBeenCalledWith(1)
    expect(FakeWebSocket.instances).toHaveLength(1)

    vi.advanceTimersByTime(RECONNECT_DELAYS_MS[0])
    expect(FakeWebSocket.instances).toHaveLength(2)
    FakeWebSocket.last().drop() // fails again: waits longer
    expect(onDisconnect).toHaveBeenLastCalledWith(2)
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS[1] - 1)
    expect(FakeWebSocket.instances).toHaveLength(2)
    vi.advanceTimersByTime(1)
    expect(FakeWebSocket.instances).toHaveLength(3)

    FakeWebSocket.last().open()
    FakeWebSocket.last().receive(READY)
    FakeWebSocket.last().drop()
    expect(onDisconnect).toHaveBeenLastCalledWith(1) // back-off reset
  })

  it('pings to keep the connection alive', () => {
    vi.useFakeTimers()
    const { client } = makeClient()
    client.connect()
    const ws = FakeWebSocket.last()
    ws.open()
    vi.advanceTimersByTime(PING_INTERVAL_MS)
    expect(ws.lastMessage()).toEqual({ type: 'ping' })
  })

  it('close() stops reconnecting', () => {
    vi.useFakeTimers()
    const { client, onDisconnect } = makeClient()
    client.connect()
    FakeWebSocket.last().open()
    client.close()
    vi.advanceTimersByTime(60_000)
    expect(onDisconnect).not.toHaveBeenCalled()
    expect(FakeWebSocket.instances).toHaveLength(1)
  })

  it('reconnectNow skips the wait', () => {
    vi.useFakeTimers()
    const { client } = makeClient()
    client.connect()
    FakeWebSocket.last().drop()
    client.reconnectNow()
    expect(FakeWebSocket.instances).toHaveLength(2)
  })

  it('builds the URL from the page location', () => {
    expect(sessionUrl()).toBe(`ws://${window.location.host}/ws/learning-session`)
  })
})
