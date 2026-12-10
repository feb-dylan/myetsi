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
import { AuthContext } from '../../auth/authContext'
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
import { ASSISTANT_PHRASES, assistantSubjectName } from '../../services/assistantSpeech'
import {
  dispatchAppCommand,
  dispatchQuizAnswer,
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
import { secondaryButton } from '../AudioPlayer/AudioPlayer'
import { inputClass } from '../Form/styles'

/** Silence after speech that ends a command recording; longer than a question's
 *  auto-stop because conversational answers are full sentences. */
const COMMAND_SILENCE_MS = 2500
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
 * Global voice control for the whole website: one big tap-to-talk button (or
 * Alt+Shift+V) opens the single app-wide recorder — the microphone is never open
 * otherwise. The student says anything; the command is matched locally with zero
 * AI quota cost and can navigate pages, pick subjects, ask questions on the
 * Learning page, control playback, summarize/quiz on the Study page, export
 * Braille, or save settings. Tapping while the assistant speaks cuts it off.
 * Buttons and keyboard shortcuts keep working as a backup.
 * Destructive commands (new conversation, page-registered ones) ask for a spoken "yes".
 */
export function VoiceCommandBar() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const auth = useContext(AuthContext)
  const [busy, setBusy] = useState(false)
  const [showHelp, setShowHelp] = useState(false)
  const [lastFeedback, setLastFeedback] = useState<string | null>(null)
  const [textCommand, setTextCommand] = useState('')
  const buttonRef = useRef<HTMLButtonElement>(null)
  const busyRef = useRef(false)
  const pendingRef = useRef<PendingConfirmation | null>(null)
  const confirmTimerRef = useRef<number | undefined>(undefined)
  const recorderRef = useRef<ReturnType<typeof useAudioRecorder> | null>(null)
  const conversationRef = useRef({ active: false, rounds: 0 })
  const audio = useAnswerAudio()
  const voice = useReadAloud(audio)

  const setBusyBoth = useCallback((value: boolean) => {
    busyRef.current = value
    setBusy(value)
  }, [])

  // Spoken replies follow the student's study/answer language (the same setting that
  // picks the recognizer in onStop below), not the website UI language.
  const speakFeedback = useCallback(
    (msg: string) => {
      if (readStorage(SPEAK_STORAGE_KEY) === 'false') return
      void voice.read(splitForSpeech(msg), loadAnswerLanguage())
    },
    [voice],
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

  // --- Command execution -------------------------------------------------------------

  const executeResult = useCallback(
    (result: VoiceCommandResult) => {
      // Spoken feedback in the study language (assistantSpeech); screen text stays in
      // the UI language via t(). Spoken copies never echo the transcript back.
      const phrases = ASSISTANT_PHRASES[loadAnswerLanguage()]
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
          speakFeedback(phrases.confirmed)
        } else {
          const msg = t('voiceCommands.confirmCancelled')
          feedback(msg, true)
          speakFeedback(phrases.confirmCancelled)
        }
        return
      }

      let effective = result
      if (!result.recognized || !result.action || !result.target) {
        const transcript = result.transcript
        // A quiz on screen takes the utterance as its answer first — answer words
        // (and letters) may sound like commands elsewhere, e.g. an option "History".
        if (pathname === '/study' && transcript.trim() && dispatchQuizAnswer(transcript)) {
          conversationRef.current.active = false
          feedback(t('voiceCommands.executed', { transcript }))
          return
        }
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
          speakFeedback(phrases.clarifyPrompt)
          return
        } else {
          conversationRef.current.active = false
          void playEarcon('error')
          const msg = t('voiceCommands.notUnderstood', { text: transcript })
          setLastFeedback(msg)
          announce(msg, 'assertive')
          speakFeedback(phrases.notUnderstood)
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
        speakFeedback(phrases.confirmPrompt)
        return
      }

      // Page-registered commands win over the built-in handling below.
      if (registered?.handler()) {
        const msg = t('voiceCommands.executed', { transcript: result.transcript })
        feedback(msg)
        speakFeedback(phrases.executed)
        return
      }

      // Quiz controls belong to the QuizRunner while a quiz is on screen.
      if (action === 'playback' && QUIZ_TARGETS.has(target) && pathname === '/study') {
        dispatchAppCommand({ action: 'quiz_control', target })
        const msg = t('voiceCommands.executed', { transcript: result.transcript })
        feedback(msg)
        speakFeedback(phrases.executed)
        return
      }

      if (action === 'playback' && target === 'save_settings') {
        const form = document.getElementById('settings-profile-form') as HTMLFormElement | null
        if (form) {
          form.requestSubmit()
          const msg = t('voiceCommands.executed', { transcript: result.transcript })
          feedback(msg)
          speakFeedback(phrases.executed)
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
          speakFeedback(phrases.executed)
        } else {
          feedback(t('voiceCommands.notSignedIn'), true)
        }
        return
      }

      if (action === 'playback' && target === 'photo_page') {
        const msg = t('voiceCommands.executed', { transcript: result.transcript })
        feedback(msg)
        speakFeedback(phrases.executed)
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
        speakFeedback(phrases.navigating)
        if (pathname !== target) void navigate(target)
        return
      }
      if (action === 'subject') {
        rememberSubject(target as SubjectId)
        const subjectName = t(`tutor.subjects.${target}`)
        const msg = t('voiceCommands.subjectChosen', { subject: subjectName })
        setLastFeedback(msg)
        announce(msg)
        speakFeedback(
          phrases.subjectChosen(assistantSubjectName(loadAnswerLanguage(), target as SubjectId)),
        )
        dispatchAppCommand({ action, target })
        if (pathname !== '/learn') void navigate('/learn')
        return
      }
      if (action === 'mode') {
        writeStorage(MODE_STORAGE_KEY, target as StudyMode)
        const msg = t(`tutor.modeChanged.${target}`)
        setLastFeedback(msg)
        announce(msg)
        speakFeedback(phrases.modeChanged(target as StudyMode))
        dispatchAppCommand({ action, target })
        return
      }
      if (action === 'language') {
        writeStorage(LANGUAGE_STORAGE_KEY, target as AnswerLanguage)
        const msg = t(`tutor.languageChanged.${target}`)
        setLastFeedback(msg)
        announce(msg)
        speakFeedback(phrases.languageChanged(target as AnswerLanguage))
        dispatchAppCommand({ action, target })
        return
      }
      if (action === 'study_action') {
        const msg = t('voiceCommands.openingStudy', { transcript: result.transcript })
        setLastFeedback(msg)
        announce(msg)
        speakFeedback(phrases.openingStudy)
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
          speakFeedback(phrases.helpSpoken)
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
    [auth, clearPending, feedback, navigate, pathname, speakFeedback, t],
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
      if (!conversationRef.current.active) {
        conversationRef.current = { active: true, rounds: 0 }
      }
      voice.cancel()
      audio.stop()
      void current.start()
    }
  }, [audio, voice])

  useEffect(() => clearPending, [clearPending])

  // Pages can ask the assistant to speak a prompt — the Learning page's introduction,
  // missing-choice questions and post-answer menu. Speaking never opens the mic;
  // the student taps the big button to answer.
  useEffect(() => {
    return subscribeVoicePrompts(({ message, spoken }) => {
      feedback(message)
      speakFeedback(spoken ?? message)
    })
  }, [feedback, speakFeedback])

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
      <div>
        <h2 id="voice-commands-heading" className="text-lg font-bold">
          {t('voiceCommands.title')}
        </h2>
        <p className="mt-1 text-base">{t('voiceCommands.hint')}</p>
      </div>

      <button
        ref={buttonRef}
        type="button"
        aria-pressed={isRecording}
        aria-busy={busy}
        aria-keyshortcuts="Alt+Shift+V"
        onClick={toggleListening}
        className={`touch-target mt-4 flex min-h-[4.5rem] w-full items-center justify-center gap-3 rounded-2xl px-8 py-4 text-2xl font-extrabold text-white shadow ${
          isRecording ? 'bg-red-800 hover:bg-red-900' : 'bg-blue-800 hover:bg-blue-900'
        }`}
      >
        <span aria-hidden="true" className="text-3xl">
          🎤
        </span>
        {isRecording
          ? t('voiceCommands.stopButton')
          : busy
            ? t('voiceCommands.processing')
            : t('voiceCommands.button')}
      </button>

      <div className="mt-3 flex justify-end">
        <button
          type="button"
          aria-expanded={showHelp}
          onClick={() => setShowHelp((prev) => !prev)}
          className={secondaryButton}
        >
          {showHelp ? t('voiceCommands.hideHelp') : t('voiceCommands.showHelp')}
        </button>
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
