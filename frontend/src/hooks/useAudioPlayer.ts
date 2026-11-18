import { useCallback, useEffect, useRef, useState, type SyntheticEvent } from 'react'

export type PlayerState = 'idle' | 'playing' | 'paused' | 'ended' | 'error'

/**
 * Drives a hidden <audio> element with custom buttons. Native <audio controls> differ
 * between browsers and are often poorly labelled for screen readers.
 * Spread `audioProps` onto the <audio> element.
 */
export function useAudioPlayer({ onChange }: { onChange?: (state: PlayerState) => void } = {}) {
  const audioRef = useRef<HTMLAudioElement>(null)
  const [state, setState] = useState<PlayerState>('idle')
  const stateRef = useRef<PlayerState>('idle')

  const onChangeRef = useRef(onChange)
  useEffect(() => {
    onChangeRef.current = onChange
  })

  /** `notify: false` updates state silently (no announcement). */
  const update = useCallback((next: PlayerState, notify = true) => {
    if (stateRef.current === next) return
    stateRef.current = next
    setState(next)
    if (notify) onChangeRef.current?.(next)
  }, [])

  const play = useCallback(
    async (fromStart: boolean) => {
      const audio = audioRef.current
      if (!audio) return
      if (fromStart) audio.currentTime = 0
      try {
        await audio.play()
      } catch {
        update('error')
      }
    },
    [update],
  )

  const toggle = useCallback(() => {
    if (stateRef.current === 'playing') audioRef.current?.pause()
    else void play(stateRef.current === 'ended')
  }, [play])

  const replay = useCallback(() => {
    void play(true)
  }, [play])

  const pause = useCallback(() => {
    audioRef.current?.pause()
  }, [])

  /** Stop and rewind without announcing (e.g. before a new recording). */
  const reset = useCallback(() => {
    const audio = audioRef.current
    stateRef.current = 'idle' // set first so the resulting 'pause' event is ignored
    if (audio) {
      audio.pause()
      audio.currentTime = 0
    }
    update('idle', false)
    setState('idle')
  }, [update])

  const audioProps = {
    ref: audioRef,
    preload: 'auto' as const,
    onPlay: () => update('playing'),
    onPause: (event: SyntheticEvent<HTMLAudioElement>) => {
      // 'pause' also fires when playback ends (let 'ended' win) and after reset().
      if (event.currentTarget.ended || stateRef.current === 'idle') return
      update('paused')
    },
    onEnded: () => update('ended'),
    onError: () => update('error'),
  }

  return { state, toggle, replay, pause, reset, audioProps }
}
