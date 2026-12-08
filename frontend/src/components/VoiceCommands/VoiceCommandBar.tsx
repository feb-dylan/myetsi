import {
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation, useNavigate } from 'react-router'

import { announce } from '../../accessibility/announcements'
import { AuthContext, displayName } from '../../auth/authContext'
import { playEarcon } from '../../accessibility/earcons'
import { useKeyboardShortcuts } from '../../accessibility/keyboard'
import { useAnswerAudio } from '../../hooks/useAnswerAudio'
import { useAudioRecorder } from '../../hooks/useAudioRecorder'
import { splitForSpeech, useReadAloud } from '../../hooks/useReadAloud'
import { type AnswerLanguage, type StudyMode, type SubjectId } from '../../services/api'
import {
  LANGUAGE_STORAGE_KEY,
  loadAnswerLanguage,
  MODE_STORAGE_KEY,
  readStorage,
  rememberSubject,
  SPEAK_STORAGE_KEY,
  writeStorage,
} from '../../services/preferences'
import {
  dispatchAppCommand,
  extractIntentFromText,
  findRegisteredVoiceCommand,
  looksLikeQuestion,
  matchVoiceCommandText,
  runRegisteredVoiceCommand,
  sendVoiceCommandAudio,
  subscribeVoicePrompts,
  type CommandAction,
  type VoiceCommandResult,
} from '../../services/voiceCommands'
import { WakeWordListener, wakeWordSupported } from '../../services/wakeWord'
import { secondaryButton } from '../AudioPlayer/AudioPlayer'
import { inputClass } from '../Form/styles'

/** Silence after speech that ends a command recording; longer than a question's
 *  auto-stop because conversational answers are full sentences. */
const COMMAND_SILENCE_MS = 2500
const WAKE_STORAGE_KEY = 'myetsi.wakeWord'
const CONFIRM_TIMEOUT_MS = 15_000
/** Playback targets that belong to the quiz runner while on the Study page. */
const QUIZ_TARGETS = new Set(['next', 'restart', 'exit', 'read_again'])

interface PendingConfirmation {
  action: CommandAction
  target: string
  transcript: string
}

/** A spoken "yes" answers a confirmation prompt; anything else cancels it. */
function isConfirmationText(transcript: string): boolean {
  const text = transcript.trim().toLowerCase()
  return (
    /(^|\s)yes(\s|$)/.test(text) || text === 'ok' || text.includes('ဟုတ်ကဲ့') || text.includes('အတည်ပြု')
  )
}

/**
 * Global voice control for the whole website: a wake word ("MyETSI") or push-to-talk
 * (button / Alt+Shift+V) starts the single app-wide recorder; the command is matched
 * locally with zero AI quota cost and can navigate pages, pick subjects, ask questions
 * on the Learning page, control playback, summarize/quiz on the Study page, export
 * Braille, or save settings. Buttons and keyboard shortcuts keep working as a backup.
 * Destructive commands (new conversation, page-registered ones) ask for a spoken "yes".
 */
export function VoiceCommandBar() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const auth = useContext(AuthContext)
  const [busy, setBusy] = useState(false)
  const [showHelp, setShowHelp] = useState(false)
  const [lastFeedback, setLastFeedback] = useState<string | null>(null)
  const [textCommand, setTextCommand] = useState('')
  const [wakeSupported] = useState(() => wakeWordSupported())
  // The wake word is opt-in: by default the microphone opens only when the student
  // taps the Voice command button (or Alt+Shift+V), never continuously.
  const [wakeEnabled, setWakeEnabled] = useState(
    () => wakeWordSupported() && readStorage(WAKE_STORAGE_KEY) === 'true',
  )
  const buttonRef = useRef<HTMLButtonElement>(null)
  const busyRef = useRef(false)
  const pendingRef = useRef<PendingConfirmation | null>(null)
  const confirmTimerRef = useRef<number | undefined>(undefined)
  const recorderRef = useRef<ReturnType<typeof useAudioRecorder> | null>(null)
  const conversationRef = useRef({ active: false, rounds: 0 })
  const audio = useAnswerAudio()
  const voice = useReadAloud(audio)
  const audioStateRef = useRef<string>('idle')
  useEffect(() => {
    audioStateRef.current = audio.state
  }, [audio.state])

  const setBusyBoth = useCallback((value: boolean) => {
    busyRef.current = value
    setBusy(value)
  }, [])

  const speakFeedback = useCallback(
    (msg: string) => {
      if (readStorage(SPEAK_STORAGE_KEY) === 'false') return
      const lang: AnswerLanguage = i18n.language === 'en' ? 'en' : 'my'
      void voice.read(splitForSpeech(msg), lang)
    },
    [i18n.language, voice],
  )

  const clearPending = useCallback(() => {
    pendingRef.current = null
    window.clearTimeout(confirmTimerRef.current)
    confirmTimerRef.current = undefined
  }, [])

  const feedback = useCallback((msg: string, assertive = false) => {
    setLastFeedback(msg)
    announce(msg, assertive ? 'assertive' : 'polite')
  }, [])

  /** Speak a message, wait for the spoken audio to finish, then start listening —
   *  so the microphone never records the assistant's own greeting. */
  const speakThenListen = useCallback(
    async (msg: string) => {
      if (readStorage(SPEAK_STORAGE_KEY) !== 'false') {
        const lang: AnswerLanguage = i18n.language === 'en' ? 'en' : 'my'
        await voice.read(splitForSpeech(msg), lang)
        const startedAt = Date.now()
        while (Date.now() - startedAt < 12_000) {
          const state = audioStateRef.current
          if (state === 'ended' || state === 'stopped' || state === 'idle') break
          await new Promise((resolve) => window.setTimeout(resolve, 200))
        }
      }
      const current = recorderRef.current
      if (!current || busyRef.current) return
      if (current.status === 'idle' || current.status === 'recorded') {
        void current.start()
      }
    },
    [i18n.language, voice],
  )

  /** Wake-word entry point: greet by name, offer the menus, then listen. */
  const beginConversation = useCallback(async () => {
    conversationRef.current = { active: true, rounds: 0 }
    const name =
      auth?.status === 'signedIn' && auth.student
        ? displayName(auth.student)
        : t('voiceCommands.guestName')
    const msg = t('voiceCommands.greeting', { name })
    feedback(msg)
    await speakThenListen(msg)
  }, [auth, feedback, speakThenListen, t])

  // --- Command execution -------------------------------------------------------------

  const executeResult = useCallback(
    (result: VoiceCommandResult) => {
      // A pending confirmation takes the next utterance as its answer.
      const pending = pendingRef.current
      if (pending) {
        clearPending()
        if (isConfirmationText(result.transcript)) {
          if (!runRegisteredVoiceCommand(pending.action, pending.target)) {
            dispatchAppCommand({ action: pending.action, target: pending.target })
          }
          const msg = t('voiceCommands.confirmed', { text: pending.transcript })
          feedback(msg)
          speakFeedback(msg)
        } else {
          const msg = t('voiceCommands.confirmCancelled')
          feedback(msg, true)
          speakFeedback(msg)
        }
        return
      }

      let effective = result
      if (!result.recognized || !result.action || !result.target) {
        const transcript = result.transcript
        const intent = extractIntentFromText(transcript)
        const onLearn = pathname === '/learn'
        // Explicit study/playback destinations still win on the Learning page; subject or
        // destination words inside a spoken question belong to the tutor there.
        const intentUsable =
          intent !== null &&
          !(onLearn && (intent.action === 'subject' || intent.action === 'navigate'))
        if (intentUsable && intent) {
          effective = {
            ...result,
            recognized: true,
            action: intent.action,
            target: intent.target,
            confidence: intent.score,
          }
        } else if (onLearn && transcript.trim()) {
          conversationRef.current.active = false
          dispatchAppCommand({ action: 'question', target: transcript })
          feedback(t('voiceCommands.questionSent', { text: transcript }))
          return
        } else if (transcript.trim() && looksLikeQuestion(transcript)) {
          // A spoken question from anywhere else: go to the Learning page and ask it there.
          conversationRef.current.active = false
          feedback(t('voiceCommands.questionSent', { text: transcript }))
          void navigate('/learn')
          window.setTimeout(() => {
            dispatchAppCommand({ action: 'question', target: transcript })
          }, 800)
          return
        } else if (
          transcript.trim() &&
          conversationRef.current.active &&
          conversationRef.current.rounds < 1
        ) {
          conversationRef.current.rounds += 1
          const msg = t('voiceCommands.clarifyPrompt')
          feedback(msg, true)
          void speakThenListen(msg)
          return
        } else {
          conversationRef.current.active = false
          void playEarcon('error')
          const msg = t('voiceCommands.notUnderstood', { text: transcript })
          setLastFeedback(msg)
          announce(msg, 'assertive')
          speakFeedback(msg)
          return
        }
      }
      conversationRef.current.active = false

      const { action, target } = effective
      if (!action || !target) return

      // Destructive commands need a spoken "yes" first.
      const registered = findRegisteredVoiceCommand(action, target)
      if ((action === 'playback' && target === 'new_conversation') || registered?.destructive) {
        pendingRef.current = { action, target, transcript: result.transcript }
        confirmTimerRef.current = window.setTimeout(clearPending, CONFIRM_TIMEOUT_MS)
        const msg = t('voiceCommands.confirmPrompt', { text: result.transcript })
        feedback(msg, true)
        speakFeedback(msg)
        return
      }

      // Page-registered commands win over the built-in handling below.
      if (registered?.handler()) {
        const msg = t('voiceCommands.executed', { transcript: result.transcript })
        feedback(msg)
        speakFeedback(msg)
        return
      }

      // Quiz controls belong to the QuizRunner while a quiz is on screen.
      if (action === 'playback' && QUIZ_TARGETS.has(target) && pathname === '/study') {
        dispatchAppCommand({ action: 'quiz_control', target })
        const msg = t('voiceCommands.executed', { transcript: result.transcript })
        feedback(msg)
        speakFeedback(msg)
        return
      }

      if (action === 'playback' && target === 'save_settings') {
        const form = document.getElementById('settings-profile-form') as HTMLFormElement | null
        if (form) {
          form.requestSubmit()
          const msg = t('voiceCommands.executed', { transcript: result.transcript })
          feedback(msg)
          speakFeedback(msg)
        } else {
          void playEarcon('error')
          feedback(t('voiceCommands.failed'), true)
        }
        return
      }

      if (action === 'playback' && target === 'logout') {
        if (auth?.status === 'signedIn') {
          void auth.signOut()
          const msg = t('voiceCommands.executed', { transcript: result.transcript })
          feedback(msg)
          speakFeedback(msg)
        } else {
          feedback(t('voiceCommands.notSignedIn'), true)
        }
        return
      }

      if (action === 'playback' && target === 'photo_page') {
        const msg = t('voiceCommands.executed', { transcript: result.transcript })
        feedback(msg)
        speakFeedback(msg)
        if (pathname === '/learn') {
          dispatchAppCommand({ action, target })
        } else {
          void navigate('/learn')
          window.setTimeout(() => dispatchAppCommand({ action, target }), 800)
        }
        return
      }

      if (action === 'navigate') {
        const msg = t('voiceCommands.navigating', { transcript: result.transcript })
        setLastFeedback(msg)
        announce(msg)
        speakFeedback(msg)
        if (pathname !== target) void navigate(target)
        return
      }
      if (action === 'subject') {
        rememberSubject(target as SubjectId)
        const subjectName = t(`tutor.subjects.${target}`)
        const msg = t('voiceCommands.subjectChosen', { subject: subjectName })
        setLastFeedback(msg)
        announce(msg)
        speakFeedback(msg)
        dispatchAppCommand({ action, target })
        if (pathname !== '/learn') void navigate('/learn')
        return
      }
      if (action === 'mode') {
        writeStorage(MODE_STORAGE_KEY, target as StudyMode)
        const msg = t(`tutor.modeChanged.${target}`)
        setLastFeedback(msg)
        announce(msg)
        speakFeedback(msg)
        dispatchAppCommand({ action, target })
        return
      }
      if (action === 'language') {
        writeStorage(LANGUAGE_STORAGE_KEY, target as AnswerLanguage)
        const msg = t(`tutor.languageChanged.${target}`)
        setLastFeedback(msg)
        announce(msg)
        speakFeedback(msg)
        dispatchAppCommand({ action, target })
        return
      }
      if (action === 'study_action') {
        const msg = t('voiceCommands.openingStudy', { transcript: result.transcript })
        setLastFeedback(msg)
        announce(msg)
        speakFeedback(msg)
        if (pathname === '/study') {
          dispatchAppCommand({ action, target })
        } else {
          void navigate(`/study?action=${target}`)
        }
        return
      }
      if (action === 'playback') {
        if (target === 'help') {
          setShowHelp(true)
          const msg = t('voiceCommands.helpSpoken')
          setLastFeedback(msg)
          announce(msg)
          speakFeedback(msg)
          return
        }
        if (target === 'braille') {
          const btn = document.querySelector<HTMLButtonElement>('[data-braille-brf-button]')
          if (btn) {
            const msg = t('voiceCommands.executed', { transcript: result.transcript })
            setLastFeedback(msg)
            announce(msg)
            btn.focus()
            btn.click()
            return
          }
          if (pathname === '/learn') {
            const msg = t('voiceCommands.noBrailleYet')
            setLastFeedback(msg)
            announce(msg, 'assertive')
            return
          }
          const msg = t('voiceCommands.openingStudy', { transcript: result.transcript })
          setLastFeedback(msg)
          announce(msg)
          if (pathname === '/study') {
            dispatchAppCommand({ action, target })
          } else {
            void navigate('/study?action=braille')
          }
          return
        }
        const msg = t('voiceCommands.executed', { transcript: result.transcript })
        setLastFeedback(msg)
        announce(msg)
        dispatchAppCommand({ action, target })
      }
    },
    [auth, clearPending, feedback, navigate, pathname, speakFeedback, speakThenListen, t],
  )

  // --- Recording (the single app-wide recorder) ---------------------------------------

  const recorder = useAudioRecorder({
    silenceStopMs: COMMAND_SILENCE_MS,
    onStart: () => {
      void playEarcon('start')
      // Stop any spoken answer / pending page question so the mic only hears the student.
      dispatchAppCommand({ action: 'playback', target: 'stop' })
      const msg = t('voiceCommands.listening')
      setLastFeedback(msg)
      announce(msg)
    },
    onStop: async ({ blob }) => {
      void playEarcon('stop')
      setBusyBoth(true)
      try {
        const result = await sendVoiceCommandAudio(blob, loadAnswerLanguage())
        executeResult(result)
      } catch (err) {
        void playEarcon('error')
        const code = err instanceof Error ? err.message : 'transcription_failed'
        const msg = t(`voice.uploadErrors.${code}`, {
          defaultValue: t('voice.uploadErrors.transcription_failed'),
        })
        setLastFeedback(msg)
        announce(msg, 'assertive')
      } finally {
        setBusyBoth(false)
      }
    },
    onError: (code) => {
      void playEarcon('error')
      const msg = t(`voice.errors.${code}`)
      setLastFeedback(msg)
      announce(msg, 'assertive')
    },
  })
  useEffect(() => {
    recorderRef.current = recorder
  }, [recorder])

  const toggleListening = useCallback(() => {
    const current = recorderRef.current
    if (!current || busyRef.current) return
    if (current.status === 'recording') {
      current.stop()
    } else if (current.status === 'idle' || current.status === 'recorded') {
      // Barge-in: tapping the mic while the assistant is speaking cuts the speech
      // off and starts listening immediately, instead of waiting for it to finish.
      voice.cancel()
      audio.stop()
      void current.start()
    }
  }, [audio, voice])

  // --- Wake word ------------------------------------------------------------------------

  const handleWakeDenied = useCallback(() => {
    setWakeEnabled(false)
    writeStorage(WAKE_STORAGE_KEY, 'false')
    feedback(t('voiceCommands.wakeDenied'), true)
  }, [feedback, t])

  const wakeLang = i18n.language === 'en' ? 'en-US' : 'my-MM'
  useEffect(() => {
    if (!wakeEnabled || !wakeSupported || busy || recorder.status === 'recording') return
    const listener = new WakeWordListener(
      wakeLang,
      () => void beginConversation(),
      handleWakeDenied,
    )
    listener.start()
    return () => listener.stop()
  }, [
    beginConversation,
    busy,
    handleWakeDenied,
    i18n.language,
    recorder.status,
    wakeEnabled,
    wakeLang,
    wakeSupported,
  ])

  useEffect(() => clearPending, [clearPending])

  // Pages can ask the assistant to speak a prompt and (optionally) listen after it —
  // the Learning page's introduction, missing-choice questions and post-answer menu.
  useEffect(() => {
    return subscribeVoicePrompts(({ message, listenAfter }) => {
      feedback(message)
      if (listenAfter === false) {
        speakFeedback(message)
      } else {
        void speakThenListen(message)
      }
    })
  }, [feedback, speakFeedback, speakThenListen])

  function toggleWake() {
    const next = !wakeEnabled
    setWakeEnabled(next)
    writeStorage(WAKE_STORAGE_KEY, next ? 'true' : 'false')
    feedback(t(next ? 'voiceCommands.wakeOn' : 'voiceCommands.wakeOff'))
  }

  useKeyboardShortcuts(
    useMemo(
      () => [
        {
          code: 'KeyV',
          modifiers: 'alt+shift' as const,
          handler: () => {
            buttonRef.current?.focus()
            toggleListening()
          },
        },
      ],
      [toggleListening],
    ),
  )

  const isRecording = recorder.status === 'recording'

  async function submitTextCommand(event: FormEvent) {
    event.preventDefault()
    const trimmed = textCommand.trim()
    if (!trimmed || busy) return
    const hadPending = pendingRef.current !== null
    setBusyBoth(true)
    try {
      const result = await matchVoiceCommandText(trimmed)
      executeResult(result)
      if (result.recognized || hadPending) setTextCommand('')
    } catch {
      void playEarcon('error')
      const msg = t('voiceCommands.failed')
      setLastFeedback(msg)
      announce(msg, 'assertive')
    } finally {
      setBusyBoth(false)
    }
  }

  return (
    <section
      aria-labelledby="voice-commands-heading"
      className="mx-auto w-full max-w-2xl px-6 py-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="voice-commands-heading" className="text-lg font-bold">
            {t('voiceCommands.title')}
          </h2>
          <p className="text-base">{t('voiceCommands.hint')}</p>
          {!wakeSupported && <p className="mt-1 text-base">{t('voiceCommands.wakeUnsupported')}</p>}
        </div>
        <div className="flex flex-wrap gap-3">
          <button
            ref={buttonRef}
            type="button"
            aria-pressed={isRecording}
            aria-busy={busy}
            aria-keyshortcuts="Alt+Shift+V"
            onClick={toggleListening}
            className={secondaryButton}
          >
            {isRecording
              ? t('voiceCommands.stopButton')
              : busy
                ? t('voiceCommands.processing')
                : t('voiceCommands.button')}
          </button>
          <button
            type="button"
            aria-pressed={wakeEnabled}
            disabled={!wakeSupported}
            onClick={toggleWake}
            className={secondaryButton}
          >
            {wakeEnabled ? t('voiceCommands.wakeOn') : t('voiceCommands.wakeOff')}
          </button>
          <button
            type="button"
            aria-expanded={showHelp}
            onClick={() => setShowHelp((prev) => !prev)}
            className={secondaryButton}
          >
            {showHelp ? t('voiceCommands.hideHelp') : t('voiceCommands.showHelp')}
          </button>
        </div>
      </div>

      {lastFeedback && (
        <p className="mt-3 text-base font-bold" data-testid="voice-command-feedback">
          {lastFeedback}
        </p>
      )}

      {showHelp && (
        <div className="mt-4 space-y-3 rounded-lg border-2 border-gray-300 bg-gray-50 p-4">
          <p className="text-base font-bold">{t('voiceCommands.examplesTitle')}</p>
          <ul className="list-disc space-y-1 ps-6 text-base">
            <li>{t('voiceCommands.examples.subjects')}</li>
            <li>{t('voiceCommands.examples.study')}</li>
            <li>{t('voiceCommands.examples.modes')}</li>
            <li>{t('voiceCommands.examples.playback')}</li>
            <li>{t('voiceCommands.examples.navigation')}</li>
          </ul>
          <form onSubmit={(e) => void submitTextCommand(e)} className="flex flex-wrap gap-2 pt-2">
            <label htmlFor="voice-command-text" className="sr-only">
              {t('voiceCommands.typeLabel')}
            </label>
            <input
              id="voice-command-text"
              type="text"
              value={textCommand}
              onChange={(e) => setTextCommand(e.target.value)}
              placeholder={t('voiceCommands.typePlaceholder')}
              maxLength={300}
              className={`${inputClass} mt-0 flex-1`}
            />
            <button type="submit" aria-disabled={busy} className={secondaryButton}>
              {t('voiceCommands.runText')}
            </button>
          </form>
        </div>
      )}
    </section>
  )
}
