import { useTranslation } from 'react-i18next'

import { SHORTCUTS } from '../../accessibility/keyboard'
import type { useAudioPlayer } from '../../hooks/useAudioPlayer'

interface AudioPlayerProps {
  src: string
  player: ReturnType<typeof useAudioPlayer>
}

export const secondaryButton =
  'touch-target inline-flex items-center justify-center rounded-lg border-2 border-blue-800 bg-white px-5 py-3 text-lg font-bold text-blue-800 hover:bg-blue-50'

/** Play/pause + play-from-start buttons driving a hidden <audio> element. */
export function AudioPlayer({ src, player }: AudioPlayerProps) {
  const { t } = useTranslation()
  const isPlaying = player.state === 'playing'

  return (
    <>
      {/* oxlint-disable-next-line jsx-a11y/media-has-caption -- the student's own recording; there is no text to caption yet */}
      <audio src={src} {...player.audioProps} className="hidden" />
      <button
        type="button"
        onClick={player.toggle}
        aria-keyshortcuts={SHORTCUTS.play}
        className={secondaryButton}
      >
        {isPlaying ? t('voice.pause') : t('voice.play')}
      </button>
      <button
        type="button"
        onClick={player.replay}
        aria-keyshortcuts={SHORTCUTS.replay}
        className={secondaryButton}
      >
        {t('voice.replay')}
      </button>
    </>
  )
}
