import { useTranslation } from 'react-i18next'

import { SHORTCUTS } from '../../accessibility/keyboard'
import type { AnswerAudioState } from '../../hooks/useAnswerAudio'
import { secondaryButton } from '../AudioPlayer/AudioPlayer'

interface Props {
  state: AnswerAudioState
  onToggle: () => void
  onRepeat: () => void
  onStop: () => void
}

const TOGGLE_LABEL: Record<AnswerAudioState, string> = {
  idle: 'answerAudio.play',
  waiting: 'answerAudio.pause',
  playing: 'answerAudio.pause',
  paused: 'answerAudio.resume',
  stopped: 'answerAudio.playAgain',
  ended: 'answerAudio.playAgain',
}

/**
 * Controls for the spoken answer: Pause/Resume (one toggle, so focus stays on the same
 * button), Play from the start, Stop. Shown once the answer has audio.
 */
export function AnswerAudioControls({ state, onToggle, onRepeat, onStop }: Props) {
  const { t } = useTranslation()
  const active = state === 'playing' || state === 'waiting' || state === 'paused'
  return (
    <fieldset className="mt-4 flex flex-wrap gap-3">
      <legend className="mb-2 text-lg font-bold">{t('answerAudio.title')}</legend>
      <button
        type="button"
        onClick={onToggle}
        aria-keyshortcuts={SHORTCUTS.play}
        className={secondaryButton}
      >
        {t(TOGGLE_LABEL[state])}
      </button>
      <button
        type="button"
        onClick={onRepeat}
        aria-keyshortcuts={SHORTCUTS.replay}
        className={secondaryButton}
      >
        {t('answerAudio.repeat')}
      </button>
      <button
        type="button"
        onClick={onStop}
        aria-keyshortcuts={SHORTCUTS.stop}
        aria-disabled={!active}
        className={secondaryButton}
      >
        {t('answerAudio.stop')}
      </button>
      <p data-testid="answer-audio-state" className="w-full text-base">
        {t(`answerAudio.state.${state}`)}
      </p>
    </fieldset>
  )
}
