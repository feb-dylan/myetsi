import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { announce, type Politeness } from '../../accessibility/announcements'
import { playEarcon } from '../../accessibility/earcons'
import { SHORTCUTS, useKeyboardShortcuts } from '../../accessibility/keyboard'
import { useAudioPlayer, type PlayerState } from '../../hooks/useAudioPlayer'
import { useAudioRecorder, type Recording } from '../../hooks/useAudioRecorder'
import { ApiError, transcribeAudio } from '../../services/api'
import { AudioPlayer, secondaryButton } from '../AudioPlayer/AudioPlayer'

/** Announce a warning this long before the recording limit. */
export const WARN_BEFORE_LIMIT_MS = 10_000

interface Message {
  key: string
  params?: Record<string, string | number>
  politeness?: Politeness
  /** Show on screen without speaking (e.g. "Playing": the audio itself is the feedback). */
  silent?: boolean
}

const startCue = () => playEarcon('start')

const PLAYER_MESSAGES: Partial<Record<PlayerState, Message>> = {
  playing: { key: 'voice.status.playing', silent: true },
  paused: { key: 'voice.status.paused' },
  ended: { key: 'voice.status.ended' },
  error: { key: 'voice.errors.playback_failed', politeness: 'assertive' },
}

function formatTime(ms: number): string {
  const total = Math.floor(ms / 1000)
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}

/** Hands-free mode: stop after this much silence once the student has spoken. */
export const SILENCE_STOP_MS = 2_000

interface VoiceControlsProps {
  /** Called with the recognized Burmese text, e.g. to send it to the AI tutor. */
  onTranscript?: (text: string) => void
  /**
   * Hands-free mode (learning session): the recording is handed over as soon as it stops,
   * with no Play/Send step, and recording also stops after a pause in speech. The caller
   * announces what happens next.
   */
  onRecorded?: (recording: Recording) => void
  /** Called in the click/key handler just before recording starts (e.g. stop the answer). */
  onRecordStart?: () => void
}

/**
 * The voice session controls.
 *
 * One Record/Stop toggle: focus never moves or disappears, so the student presses the
 * same button twice. Every state change is shown on screen AND announced via the live
 * region; recording start/stop also play earcons.
 */
export function VoiceControls({
  onTranscript,
  onRecorded,
  onRecordStart,
}: VoiceControlsProps = {}) {
  const handsFree = onRecorded !== undefined
  const { t } = useTranslation()
  const [sending, setSending] = useState(false)
  const [message, setMessage] = useState<Message>({ key: 'voice.status.idle' })
  /** Recognized Burmese text of the current recording. */
  const [transcript, setTranscript] = useState<string | null>(null)

  const say = useCallback(
    (msg: Message) => {
      setMessage(msg)
      if (!msg.silent) announce(t(msg.key, msg.params ?? {}), msg.politeness)
    },
    [t],
  )

  const recorder = useAudioRecorder({
    beforeStart: startCue,
    warnBeforeMs: WARN_BEFORE_LIMIT_MS,
    silenceStopMs: handsFree ? SILENCE_STOP_MS : undefined,
    onRequesting: () => say({ key: 'voice.status.requesting' }),
    onStart: () => {
      setTranscript(null) // a new question replaces the previous transcript
      say({ key: 'voice.status.recording' })
    },
    onTimeWarning: () =>
      say({ key: 'voice.status.timeWarning', params: { seconds: WARN_BEFORE_LIMIT_MS / 1000 } }),
    onStop: (recording, reason) => {
      void playEarcon('stop')
      if (onRecorded) {
        // Shown, not spoken: the page announces "recognizing your speech" right away.
        say({ key: 'voice.status.autoSending', silent: true })
        onRecorded(recording)
        return
      }
      say(
        reason === 'limit'
          ? { key: 'voice.status.limitReached', params: { seconds: recorder.maxDurationMs / 1000 } }
          : {
              key: 'voice.status.recorded',
              params: { seconds: Math.max(1, Math.round(recording.durationMs / 1000)) },
            },
      )
    },
    onError: (code) => {
      void playEarcon('error')
      say({ key: `voice.errors.${code}`, politeness: 'assertive' })
    },
  })

  const player = useAudioPlayer({
    onChange: (state) => {
      const msg = PLAYER_MESSAGES[state]
      if (msg) say(msg)
    },
  })

  const isRecording = recorder.status === 'recording'
  // In hands-free mode the recording is sent at once, so there is nothing to review.
  const hasRecording = !handsFree && recorder.recording !== null && !isRecording

  const toggleRecording = useCallback(() => {
    if (recorder.status === 'recording') {
      recorder.stop()
    } else {
      player.reset() // never record while the previous recording is playing
      onRecordStart?.()
      void recorder.start()
    }
  }, [recorder, player, onRecordStart])

  const send = useCallback(async () => {
    const recording = recorder.recording
    if (!recording || sending || recorder.status === 'recording') return
    player.pause()
    setSending(true)
    say({ key: 'voice.status.sending' })
    try {
      const result = await transcribeAudio(recording.blob)
      setTranscript(result.text)
      // One combined announcement: two quick ones in a row would cut each other off.
      say({
        key: onTranscript ? 'voice.status.sentAsking' : 'voice.status.sent',
        params: { text: result.text },
      })
      onTranscript?.(result.text)
    } catch (err) {
      void playEarcon('error')
      const code = err instanceof ApiError ? err.code : 'server'
      say({ key: `voice.uploadErrors.${code}`, politeness: 'assertive' })
    } finally {
      setSending(false)
    }
  }, [recorder.recording, recorder.status, sending, player, say, onTranscript])

  useKeyboardShortcuts([
    { code: 'KeyR', modifiers: 'alt+shift', handler: toggleRecording },
    {
      code: 'KeyP',
      modifiers: 'alt+shift',
      handler: () => (hasRecording ? player.toggle() : false),
    },
    {
      code: 'KeyA',
      modifiers: 'alt+shift',
      handler: () => (hasRecording ? player.replay() : false),
    },
    {
      code: 'KeyS',
      modifiers: 'alt+shift',
      handler: () => (hasRecording ? void send() : false),
    },
    {
      code: 'Escape',
      modifiers: 'none',
      handler: () => {
        if (isRecording) return recorder.stop()
        if (player.state === 'playing') return player.pause()
        return false // nothing to stop: leave Escape to the browser / screen reader
      },
    },
  ])

  const isError = message.politeness === 'assertive'

  return (
    <div className="mt-4 space-y-6">
      <p
        data-testid="voice-status"
        className={`rounded-lg border-2 p-4 text-lg ${
          isError ? 'border-red-700 bg-red-50 text-red-900' : 'border-gray-300 bg-gray-50'
        }`}
      >
        {t(message.key, message.params ?? {})}
      </p>

      <button
        type="button"
        onClick={toggleRecording}
        aria-keyshortcuts={SHORTCUTS.record}
        className={`touch-target w-full rounded-xl px-6 py-6 text-2xl font-bold text-white ${
          isRecording ? 'bg-red-700 hover:bg-red-800' : 'bg-blue-800 hover:bg-blue-900'
        }`}
      >
        <span aria-hidden="true" className="me-3">
          {isRecording ? '■' : '●'}
        </span>
        {isRecording ? t('voice.stop') : t('voice.record')}
      </button>

      {isRecording && (
        // Visual timer only; screen readers get the "10 seconds left" announcement instead
        // of a constantly changing number.
        <p aria-hidden="true" className="text-center text-xl tabular-nums">
          {formatTime(recorder.elapsedMs)} / {formatTime(recorder.maxDurationMs)}
        </p>
      )}

      {hasRecording && recorder.recording && (
        <fieldset className="flex flex-wrap gap-3">
          <legend className="sr-only">{t('voice.recordingGroup')}</legend>
          <AudioPlayer src={recorder.recording.url} player={player} />
          <button
            type="button"
            onClick={() => void send()}
            aria-keyshortcuts={SHORTCUTS.send}
            aria-busy={sending}
            className={secondaryButton}
          >
            {sending ? t('voice.sending') : t('voice.send')}
          </button>
        </fieldset>
      )}

      {transcript && (
        <section
          aria-labelledby="transcript-title"
          className="rounded-lg border-2 border-blue-800 p-4"
        >
          <h3 id="transcript-title" className="text-xl font-bold">
            {t('voice.transcriptTitle')}
          </h3>
          {/* lang="my": the transcript is always Burmese, even if the UI is in English. */}
          <p lang="my" data-testid="transcript" className="mt-2 text-2xl">
            {transcript}
          </p>
        </section>
      )}
    </div>
  )
}
