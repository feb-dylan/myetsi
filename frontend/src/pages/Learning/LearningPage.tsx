import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { announce, type Politeness } from '../../accessibility/announcements'
import { playEarcon } from '../../accessibility/earcons'
import { useKeyboardShortcuts } from '../../accessibility/keyboard'
import { usePageTitle } from '../../accessibility/usePageTitle'
import { useAuth } from '../../auth/authContext'
import { secondaryButton } from '../../components/AudioPlayer/AudioPlayer'
import { linkClass } from '../../components/Form/styles'
import { PageHeading } from '../../components/PageHeading/PageHeading'
import { BrailleExport } from '../../components/Braille/BrailleExport'
import { AnswerAudioControls } from '../../components/Tutor/AnswerAudioControls'
import { Conversation } from '../../components/Tutor/Conversation'
import { ImageQuestion } from '../../components/Tutor/ImageQuestion'
import { LanguageModeSwitch } from '../../components/Tutor/LanguageModeSwitch'
import { QuestionForm } from '../../components/Tutor/QuestionForm'
import { SubjectPicker } from '../../components/Tutor/SubjectPicker'
import { ShortcutHelp } from '../../components/VoiceControls/ShortcutHelp'
import { VoiceControls } from '../../components/VoiceControls/VoiceControls'
import { useAnswerAudio } from '../../hooks/useAnswerAudio'
import { useLearningSession } from '../../hooks/useLearningSession'
import { updateProfile } from '../../services/account'
import {
  VISIBLE_SUBJECT_IDS,
  type AnswerLanguage,
  type Grade,
  type StudyMode,
  type SubjectId,
} from '../../services/api'
import type { Stage } from '../../services/learningSession'
import {
  LANGUAGE_STORAGE_KEY,
  loadAnswerLanguage,
  loadStudyMode,
  MODE_STORAGE_KEY,
  readStorage,
  rememberSpeak,
  rememberSubject,
  SPEAK_STORAGE_KEY,
  SUBJECT_STORAGE_KEY,
  writeStorage,
} from '../../services/preferences'
import { subscribeAppCommands } from '../../services/voiceCommands'

const GRADE: Grade = 12
export { SPEAK_STORAGE_KEY, SUBJECT_STORAGE_KEY }
/** If no answer after this long, tell the student we are still working. */
export const STILL_THINKING_AFTER_MS = 15_000

/** Error codes from speech recognition: their messages live in voice.uploadErrors. */
const SPEECH_ERROR_CODES = new Set([
  'too_large',
  'unsupported_type',
  'content_mismatch',
  'empty',
  'decode_failed',
  'too_long',
  'too_short',
  'no_speech',
  'asr_unavailable',
  'transcription_failed',
])

/** Tutor error codes with their own message; anything else uses the generic one. */
const TUTOR_ERROR_CODES = new Set([
  'empty_question',
  'question_too_long',
  'unsupported_grade',
  'unsupported_subject',
  'invalid_request',
  'rate_limited',
  'llm_rate_limited',
  'llm_unavailable',
  'llm_timeout',
  'network',
  'timeout',
])

interface StatusMessage {
  key: string
  params?: Record<string, string | number>
  politeness?: Politeness
}

function loadSubject(): SubjectId {
  const saved = readStorage(SUBJECT_STORAGE_KEY)
  return saved && (VISIBLE_SUBJECT_IDS as readonly string[]).includes(saved)
    ? (saved as SubjectId)
    : 'myanmar'
}

function errorMessage(code: string, retryAfterSeconds?: number): StatusMessage {
  if (SPEECH_ERROR_CODES.has(code)) {
    return { key: `voice.uploadErrors.${code}`, politeness: 'assertive' }
  }
  const known = TUTOR_ERROR_CODES.has(code) ? code : 'llm_failed'
  if ((known === 'rate_limited' || known === 'llm_rate_limited') && retryAfterSeconds) {
    return {
      key: `tutor.errors.${known}_wait`,
      params: { seconds: retryAfterSeconds },
      politeness: 'assertive',
    }
  }
  return { key: `tutor.errors.${known}`, politeness: 'assertive' }
}

/**
 * Voice learning screen: ask by voice (hands-free: recording stops after a pause and is sent
 * automatically) or by typing, hear the answer spoken, and follow the conversation.
 */
export function LearningPage() {
  const { t } = useTranslation()
  usePageTitle(t('pages.learning.title'))
  const auth = useAuth()

  const [subject, setSubject] = useState<SubjectId>(loadSubject)
  const [speak, setSpeak] = useState(() => readStorage(SPEAK_STORAGE_KEY) !== 'false')
  const [language, setLanguage] = useState<AnswerLanguage>(loadAnswerLanguage)
  const [mode, setMode] = useState<StudyMode>(loadStudyMode)
  const [typedQuestion, setTypedQuestion] = useState('')
  const [status, setStatus] = useState<StatusMessage>({ key: 'session.connecting' })
  const latestAnswerRef = useRef<HTMLDivElement>(null)
  const speakBoxRef = useRef<HTMLInputElement>(null)
  const questionInputRef = useRef<HTMLTextAreaElement>(null)
  const stillThinkingRef = useRef<number | undefined>(undefined)
  /** Voice questions: "You said … asking the tutor" already covers the thinking stage. */
  const heardRef = useRef(false)

  const say = useCallback(
    (msg: StatusMessage, spoken?: string) => {
      setStatus(msg)
      announce(spoken ?? t(msg.key, msg.params ?? {}), msg.politeness)
    },
    [t],
  )

  const clearStillThinking = () => window.clearTimeout(stillThinkingRef.current)

  const audio = useAnswerAudio({
    onBlocked: () => announce(t('answerAudio.state.blocked'), 'assertive'),
  })

  // Only the student's own Pause/Stop are announced. Stopping because they started a new
  // recording stays silent, so it never talks over the "recording" announcement.
  const toggleAudio = useCallback(() => {
    const wasPlaying = audio.state === 'playing'
    if (!audio.toggle()) return false
    if (wasPlaying) announce(t('answerAudio.state.paused'))
    return true
  }, [audio, t])

  const stopAudio = useCallback(() => {
    if (!audio.stop()) return false
    announce(t('answerAudio.state.stopped'))
    return true
  }, [audio, t])

  const session = useLearningSession({
    grade: GRADE,
    subject,
    speak,
    language,
    mode,
    audio,
    onOpen: (reconnected) =>
      say({ key: reconnected ? 'session.reconnected' : 'tutor.status.idle' }),
    onConnectionLost: (questionLost) => {
      clearStillThinking()
      void playEarcon('error')
      say({
        key: questionLost ? 'session.reconnectingQuestionLost' : 'session.reconnecting',
        politeness: 'assertive',
      })
    },
    onStage: (stage: Stage) => {
      clearStillThinking()
      if (stage === 'transcribing') {
        heardRef.current = false
        say({ key: 'tutor.status.transcribing' })
      } else if (stage === 'thinking') {
        const msg = { key: 'tutor.status.thinking' }
        if (heardRef.current) setStatus(msg)
        else say(msg)
        stillThinkingRef.current = window.setTimeout(
          () => say({ key: 'tutor.status.stillThinking' }),
          STILL_THINKING_AFTER_MS,
        )
      }
    },
    onTranscript: (text) => {
      heardRef.current = true
      say({ key: 'tutor.status.heard', params: { text } })
    },
    onAnswer: (answer, willSpeak) => {
      clearStillThinking()
      heardRef.current = false
      if (willSpeak) {
        // The answer is about to be spoken: a short notice, so the screen reader does not
        // read the whole text over the voice. The text stays in the conversation.
        say({ key: 'tutor.status.answeredSpeaking' })
      } else {
        say(
          { key: 'tutor.status.answered' },
          t('tutor.status.answerSpoken', { answer: answer.content }),
        )
      }
    },
    onAudioError: () => say({ key: 'tutor.status.audioFailed', politeness: 'assertive' }),
    onError: (code, retryAfterSeconds) => {
      clearStillThinking()
      heardRef.current = false
      void playEarcon('error')
      say(errorMessage(code, retryAfterSeconds))
    },
  })

  const ask = useCallback(
    (question: string) => {
      audio.unlock() // inside the click/key handler: lets mobile browsers play the answer
      audio.stop()
      heardRef.current = false
      return session.askText(question)
    },
    [audio, session],
  )

  const onRecordStart = useCallback(() => {
    // Interrupt: the student is speaking, so stop the answer and any pending question.
    audio.unlock()
    audio.stop()
    session.cancel()
    clearStillThinking()
  }, [audio, session])

  const onRecorded = useCallback(
    (recording: { blob: Blob }) => {
      void session.askAudio(recording.blob)
    },
    [session],
  )

  const caps = session.capabilities
  const ttsAvailable = (language === 'en' ? caps?.ttsEn : caps?.tts) !== false
  /** The Burmese voice skips English words, so English answers are best read by the screen reader. */
  const showEnglishTip = language === 'my' && subject === 'english' && speak && ttsAvailable
  /** English voice questions need Whisper on the server; typing always works. */
  const englishVoiceMissing = language === 'en' && caps?.asrEn === false

  function changeSubject(next: SubjectId) {
    setSubject(next)
    rememberSubject(next)
    if (language === 'my' && next === 'english' && speak && ttsAvailable) {
      announce(t('tutor.englishTip'))
    }
  }

  function changeLanguage(next: AnswerLanguage) {
    setLanguage(next)
    writeStorage(LANGUAGE_STORAGE_KEY, next)
    audio.stop() // the old answer is in the other language
    announce(t(`tutor.languageChanged.${next}`))
  }

  function changeMode(next: StudyMode) {
    setMode(next)
    writeStorage(MODE_STORAGE_KEY, next)
    announce(t(`tutor.modeChanged.${next}`))
  }

  function changeSpeak(next: boolean) {
    setSpeak(next)
    rememberSpeak(next)
    if (!next) audio.stop()
    // Signed in: the same setting as in Settings, so keep the account in step.
    if (auth.status === 'signedIn') {
      updateProfile({ speak_answers: next })
        .then(auth.update)
        .catch(() => {
          // Not critical: it still applies on this device.
        })
    }
  }

  function readWithScreenReader() {
    changeSpeak(false)
    // The tip (and this button) disappears: keep focus on the setting it changed.
    speakBoxRef.current?.focus()
    announce(t('tutor.englishTipDone'))
  }

  const newConversation = useCallback(() => {
    clearStillThinking()
    audio.reset()
    session.reset()
    say({ key: 'tutor.status.newConversation' })
  }, [audio, say, session])

  useEffect(() => {
    return subscribeAppCommands(({ action, target }) => {
      if (action === 'subject') setSubject(target as SubjectId)
      else if (action === 'question') void ask(target)
      else if (action === 'mode') setMode(target as StudyMode)
      else if (action === 'language') {
        setLanguage(target as AnswerLanguage)
        audio.stop()
      } else if (action === 'playback') {
        if (target === 'pause') toggleAudio()
        else if (target === 'resume') {
          if (audio.state === 'paused') toggleAudio()
        } else if (target === 'replay') audio.repeat()
        else if (target === 'stop') {
          if (!stopAudio() && session.cancel()) {
            clearStillThinking()
            say({ key: 'tutor.status.cancelled' })
          }
        } else if (target === 'new_conversation') {
          newConversation()
        }
      }
    })
  }, [ask, audio, newConversation, say, session, stopAudio, toggleAudio])

  useKeyboardShortcuts([
    {
      code: 'KeyL',
      modifiers: 'alt+shift',
      handler: () => {
        if (!latestAnswerRef.current) {
          say({ key: 'tutor.status.noAnswerYet' })
          return
        }
        latestAnswerRef.current.focus()
      },
    },
    { code: 'KeyP', modifiers: 'alt+shift', handler: toggleAudio },
    { code: 'KeyA', modifiers: 'alt+shift', handler: () => audio.repeat() },
    {
      code: 'Escape',
      modifiers: 'none',
      handler: () => {
        if (stopAudio()) return
        if (session.cancel()) {
          clearStillThinking()
          say({ key: 'tutor.status.cancelled' })
          return
        }
        return false
      },
    },
  ])

  const isError = status.politeness === 'assertive'
  const showAudioControls = audio.hasAudio || audio.state === 'waiting'

  return (
    <>
      <PageHeading>{t('pages.learning.title')}</PageHeading>
      <p className="mt-2 text-lg">{t('learning.intro')}</p>
      {/* Whether this conversation is saved, as the server reports it (Phase 7). */}
      {caps && (
        <p data-testid="saving-note" className="mt-2 text-base">
          {caps.signedIn
            ? caps.saving
              ? t('account.savingNote')
              : t('account.notSavingNote')
            : t('account.guestNote')}{' '}
          <Link
            to={caps.signedIn ? (caps.saving ? '/history' : '/settings') : '/login'}
            className={linkClass}
          >
            {caps.signedIn
              ? caps.saving
                ? t('account.goToHistory')
                : t('account.goToSettings')
              : t('nav.signIn')}
          </Link>
        </p>
      )}

      <p
        data-testid="tutor-status"
        aria-busy={session.busy}
        className={`mt-6 rounded-lg border-2 p-4 text-lg ${
          isError ? 'border-red-700 bg-red-50 text-red-900' : 'border-gray-300 bg-gray-50'
        }`}
      >
        {t(status.key, status.params ?? {})}
      </p>
      {session.connection === 'reconnecting' && (
        <button type="button" onClick={session.reconnect} className={`${secondaryButton} mt-3`}>
          {t('session.retryNow')}
        </button>
      )}

      <section aria-labelledby="subject-title" className="mt-8">
        <h2 id="subject-title" className="text-2xl font-bold">
          {t('tutor.subjectTitle')}
        </h2>
        <SubjectPicker grade={GRADE} subject={subject} onSubjectChange={changeSubject} />
        <LanguageModeSwitch
          subject={subject}
          language={language}
          mode={mode}
          onLanguageChange={changeLanguage}
          onModeChange={changeMode}
        />
        {englishVoiceMissing && (
          <p data-testid="english-voice-missing" className="mt-3 text-base font-bold">
            {t('tutor.englishVoiceUnavailable')}
          </p>
        )}
        <div className="mt-4 flex items-start gap-3">
          <input
            ref={speakBoxRef}
            id="speak-answers"
            type="checkbox"
            checked={speak}
            onChange={(event) => changeSpeak(event.target.checked)}
            aria-describedby="speak-answers-hint"
            className="mt-1 h-6 w-6 shrink-0"
          />
          <div>
            <label htmlFor="speak-answers" className="text-lg font-bold">
              {t('tutor.speakLabel')}
            </label>
            <p id="speak-answers-hint" className="text-base">
              {ttsAvailable ? t('tutor.speakHint') : t('tutor.ttsUnavailable')}
            </p>
          </div>
        </div>
        {showEnglishTip && (
          <div
            data-testid="english-tip"
            className="mt-4 rounded-lg border-2 border-blue-800 bg-blue-50 p-4 text-blue-950"
          >
            <p className="text-base">{t('tutor.englishTip')}</p>
            <button
              type="button"
              onClick={readWithScreenReader}
              className={`${secondaryButton} mt-3`}
            >
              {t('tutor.englishTipButton')}
            </button>
          </div>
        )}
      </section>

      <section aria-labelledby="voice-controls" className="mt-8">
        <h2 id="voice-controls" className="text-2xl font-bold">
          {t('learning.controlsTitle')}
        </h2>
        <VoiceControls onRecorded={onRecorded} onRecordStart={onRecordStart} />
      </section>

      <section aria-labelledby="typed-question-title" className="mt-8">
        <h2 id="typed-question-title" className="text-2xl font-bold">
          {t('tutor.typedTitle')}
        </h2>
        <QuestionForm
          busy={false}
          onAsk={ask}
          value={typedQuestion}
          onValueChange={setTypedQuestion}
          textareaRef={questionInputRef}
        />
      </section>

      <section aria-labelledby="image-question-title" className="mt-8">
        <h2 id="image-question-title" className="text-2xl font-bold">
          {t('imageOcr.sectionTitle')}
        </h2>
        <ImageQuestion
          language={language}
          onAsk={ask}
          onExtracted={(text) => {
            setTypedQuestion(text)
            window.setTimeout(() => questionInputRef.current?.focus(), 0)
          }}
        />
      </section>

      <section aria-labelledby="conversation-title" className="mt-8">
        <h2 id="conversation-title" className="text-2xl font-bold">
          {t('tutor.conversationTitle')}
        </h2>
        {showAudioControls && (
          <AnswerAudioControls
            state={audio.state}
            onToggle={toggleAudio}
            onRepeat={audio.repeat}
            onStop={stopAudio}
          />
        )}
        <Conversation ref={latestAnswerRef} messages={session.messages} />
        {(() => {
          const latestAnswer = session.messages.findLast((m) => m.role === 'assistant')
          return (
            latestAnswer && (
              <BrailleExport
                source={{
                  kind: 'text',
                  text: latestAnswer.content,
                  language: latestAnswer.lang ?? language,
                  filenameBase: `myetsi-${subject}-answer`,
                }}
              />
            )
          )
        })()}
        <button type="button" onClick={newConversation} className={`${secondaryButton} mt-4`}>
          {t('tutor.newConversation')}
        </button>
      </section>

      <ShortcutHelp />
    </>
  )
}
