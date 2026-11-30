import { useCallback, useEffect, useRef, useState } from 'react'

import type { AnswerLanguage, ApiErrorCode, Grade, StudyMode, SubjectId } from '../services/api'
import {
  historyForServer,
  loadConversation,
  newId,
  saveConversation,
  type ConversationMessage,
  type StoredConversation,
} from '../services/conversationStore'
import { LearningSessionClient, type ServerMessage, type Stage } from '../services/learningSession'

export type ConnectionState = 'connecting' | 'open' | 'reconnecting'
export type SessionStage = 'idle' | Stage

export interface Capabilities {
  asr: boolean
  tts: boolean
  /** English speech recognition and English voice. */
  asrEn: boolean
  ttsEn: boolean
  tutor: boolean
  /** The server recognised the login cookie (Phase 7). */
  signedIn: boolean
  /** Questions and answers are saved to the student's account. */
  saving: boolean
}

function withServerId(
  conversation: StoredConversation,
  serverId: string | null,
): StoredConversation {
  if ((conversation.serverId ?? null) === serverId) return conversation
  const next: StoredConversation = { id: conversation.id, messages: conversation.messages }
  if (serverId) next.serverId = serverId
  return next
}

/** Where spoken answer segments go (useAnswerAudio implements this). */
export interface AudioSink {
  begin: (total: number) => void
  add: (index: number, blob: Blob) => void
  finish: () => void
}

export interface SessionCallbacks {
  /** `reconnected` is true when the connection came back after a drop. */
  onOpen?: (reconnected: boolean) => void
  /**
   * Called once per outage. `questionLost` is true when a question was waiting for its
   * answer (the server forgets it), so one message can say both things.
   */
  onConnectionLost?: (questionLost: boolean) => void
  onStage?: (stage: Stage) => void
  onTranscript?: (text: string) => void
  onAnswer?: (answer: ConversationMessage, willSpeak: boolean) => void
  onAudioError?: () => void
  onError?: (code: ApiErrorCode | string, retryAfterSeconds?: number, stage?: Stage) => void
}

export interface UseLearningSessionOptions extends SessionCallbacks {
  grade: Grade
  subject: SubjectId
  /** Ask the server for spoken answers (MyanmarTTS, or Piper in English). */
  speak: boolean
  language: AnswerLanguage
  mode: StudyMode
  audio: AudioSink
  /** For tests. */
  createSocket?: (url: string) => WebSocket
  url?: string
}

/**
 * The voice learning session: one WebSocket for the whole loop, the conversation kept in the
 * browser, and the spoken answer streamed into `audio`.
 *
 * One question at a time: asking again interrupts the current one (the server cancels it).
 * ask*() resolve true once the answer arrives, false if it failed, was interrupted or the
 * connection dropped.
 */
export function useLearningSession(options: UseLearningSessionOptions) {
  const [conversation, setConversation] = useState<StoredConversation>(loadConversation)
  const [connection, setConnection] = useState<ConnectionState>('connecting')
  const [stage, setStage] = useState<SessionStage>('idle')
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null)

  const optionsRef = useRef(options)
  const conversationRef = useRef(conversation)
  useEffect(() => {
    optionsRef.current = options
    conversationRef.current = conversation
  })
  useEffect(() => saveConversation(conversation), [conversation])

  const clientRef = useRef<LearningSessionClient | null>(null)
  const turnRef = useRef(0)
  const activeTurnRef = useRef<number | null>(null)
  const questionRef = useRef<string | null>(null)
  const resolverRef = useRef<((ok: boolean) => void) | null>(null)
  const everOpenRef = useRef(false)
  const lostRef = useRef(false)

  const endTurn = useCallback((ok: boolean) => {
    activeTurnRef.current = null
    questionRef.current = null
    setStage('idle')
    const resolve = resolverRef.current
    resolverRef.current = null
    resolve?.(ok)
  }, [])

  const onMessage = useCallback(
    (message: ServerMessage, audio?: Blob) => {
      const cb = optionsRef.current
      if (message.type === 'saved') {
        // Even for an interrupted turn: later questions and reconnects use this conversation.
        setConversation((prev) => withServerId(prev, message.conversation_id))
        return
      }
      if (message.type === 'ready') {
        setCapabilities({
          asr: message.asr,
          tts: message.tts,
          asrEn: message.asr_en ?? false,
          ttsEn: message.tts_en ?? false,
          tutor: message.tutor,
          signedIn: message.signed_in ?? false,
          saving: message.saving ?? false,
        })
        // The server only continues a saved conversation it confirmed (e.g. not deleted).
        if (message.signed_in) {
          setConversation((prev) => withServerId(prev, message.conversation_id ?? null))
        }
        setConnection('open')
        const reconnected = everOpenRef.current && lostRef.current
        everOpenRef.current = true
        lostRef.current = false
        cb.onOpen?.(reconnected)
        return
      }
      if (!('turn' in message)) return
      const active = activeTurnRef.current
      // Errors without a turn (e.g. a malformed message) concern the current question.
      const isCurrent =
        active !== null &&
        (message.turn === active || (message.type === 'error' && message.turn === null))
      if (!isCurrent) return

      switch (message.type) {
        case 'status':
          setStage(message.stage)
          cb.onStage?.(message.stage)
          break
        case 'transcript':
          questionRef.current = message.text
          cb.onTranscript?.(message.text)
          break
        case 'answer': {
          const answer: ConversationMessage = {
            id: newId(),
            role: 'assistant',
            content: message.answer,
            truncated: message.truncated,
            grounded: message.grounded,
            sources: message.sources ?? [],
            lang: message.language ?? optionsRef.current.language,
            mode: message.mode ?? optionsRef.current.mode,
          }
          const question = questionRef.current ?? ''
          // Only completed question/answer pairs enter the conversation.
          setConversation((prev) => ({
            ...prev,
            messages: [
              ...prev.messages,
              { id: newId(), role: 'user', content: question, lang: answer.lang },
              answer,
            ],
          }))
          const willSpeak = message.segments > 0
          if (willSpeak) cb.audio.begin(message.segments)
          cb.onAnswer?.(answer, willSpeak)
          const resolve = resolverRef.current
          resolverRef.current = null
          resolve?.(true)
          break
        }
        case 'audio':
          if (audio) cb.audio.add(message.index, audio)
          break
        case 'audio_error':
          cb.audio.finish()
          cb.onAudioError?.()
          break
        case 'done':
          cb.audio.finish()
          endTurn(true)
          break
        case 'cancelled':
          endTurn(false)
          break
        case 'error':
          cb.audio.finish()
          endTurn(false)
          cb.onError?.(message.code, message.retry_after, message.stage)
          break
      }
    },
    [endTurn],
  )

  useEffect(() => {
    const client = new LearningSessionClient(
      {
        onMessage,
        onDisconnect: (attempt) => {
          setConnection('reconnecting')
          const questionLost = activeTurnRef.current !== null
          if (questionLost) {
            // The server forgets a turn when the connection drops.
            optionsRef.current.audio.finish()
            endTurn(false)
          }
          if (attempt === 1 && !lostRef.current) {
            lostRef.current = true
            optionsRef.current.onConnectionLost?.(questionLost)
          }
        },
      },
      () => {
        const { serverId, messages } = conversationRef.current
        return {
          grade: optionsRef.current.grade,
          subject: optionsRef.current.subject,
          speak: optionsRef.current.speak,
          language: optionsRef.current.language,
          mode: optionsRef.current.mode,
          history: historyForServer(messages),
          ...(serverId ? { conversation_id: serverId } : {}),
        }
      },
      optionsRef.current.createSocket,
      optionsRef.current.url,
    )
    clientRef.current = client
    client.connect()
    return () => {
      client.close()
      clientRef.current = null
    }
  }, [onMessage, endTurn])

  // Keep the server in step with the settings.
  const { subject, speak, language, mode } = options
  useEffect(() => {
    clientRef.current?.send({ type: 'set_subject', subject })
  }, [subject])
  useEffect(() => {
    clientRef.current?.send({ type: 'set_speak', speak })
  }, [speak])
  useEffect(() => {
    clientRef.current?.send({ type: 'set_language', language })
  }, [language])
  useEffect(() => {
    clientRef.current?.send({ type: 'set_mode', mode })
  }, [mode])

  const beginTurn = useCallback(
    (question: string | null, send: (turn: number) => boolean): Promise<boolean> => {
      const client = clientRef.current
      if (!client?.isOpen) {
        optionsRef.current.onError?.('network')
        return Promise.resolve(false)
      }
      // Interrupt: the previous question's promise settles as not answered.
      resolverRef.current?.(false)
      resolverRef.current = null
      const turn = ++turnRef.current
      activeTurnRef.current = turn
      questionRef.current = question
      // Busy right away; the server's status messages refine the stage.
      setStage(question === null ? 'transcribing' : 'thinking')
      if (!send(turn)) {
        endTurn(false)
        optionsRef.current.onError?.('network')
        return Promise.resolve(false)
      }
      return new Promise((resolve) => {
        resolverRef.current = resolve
      })
    },
    [endTurn],
  )

  const askText = useCallback(
    (question: string): Promise<boolean> => {
      const text = question.trim()
      if (!text) {
        optionsRef.current.onError?.('empty_question')
        return Promise.resolve(false)
      }
      return beginTurn(text, (turn) =>
        Boolean(clientRef.current?.send({ type: 'ask_text', question: text, turn })),
      )
    },
    [beginTurn],
  )

  const askAudio = useCallback(
    (blob: Blob): Promise<boolean> =>
      beginTurn(null, (turn) => Boolean(clientRef.current?.sendAudio(turn, blob))),
    [beginTurn],
  )

  /** Stop waiting for the current answer (the server stops working on it). */
  const cancel = useCallback(() => {
    if (activeTurnRef.current === null) return false
    clientRef.current?.send({ type: 'cancel' })
    endTurn(false)
    return true
  }, [endTurn])

  /** New conversation: cancel anything pending and forget the history (here and there). */
  const reset = useCallback(() => {
    if (activeTurnRef.current !== null) endTurn(false)
    clientRef.current?.send({ type: 'reset' })
    setConversation({ id: newId(), messages: [] })
  }, [endTurn])

  const reconnect = useCallback(() => clientRef.current?.reconnectNow(), [])

  return {
    connection,
    stage,
    busy: stage !== 'idle',
    capabilities,
    conversationId: conversation.id,
    messages: conversation.messages,
    askText,
    askAudio,
    cancel,
    reset,
    reconnect,
  }
}
