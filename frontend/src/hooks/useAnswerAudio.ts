import { useCallback, useEffect, useRef, useState } from 'react'

/**
 * Plays a spoken answer that arrives in segments (about one sentence each).
 *
 * The first segment starts playing as soon as it arrives, while later ones are still being
 * generated; if playback catches up, it waits ('waiting') and continues automatically.
 * Segments are kept until the next answer, so the whole answer can be repeated.
 *
 * States: idle (nothing) -> waiting -> playing <-> paused -> ended; stop() -> stopped.
 */
export type AnswerAudioState = 'idle' | 'waiting' | 'playing' | 'paused' | 'stopped' | 'ended'

/** A 0-sample WAV, played during a click so mobile browsers allow later automatic playback. */
const SILENT_WAV =
  'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA='

export interface AnswerAudioOptions {
  onChange?: (state: AnswerAudioState) => void
  /** The browser refused to start playback (autoplay policy): ask the student to press Play. */
  onBlocked?: () => void
}

function safePlay(audio: HTMLAudioElement): Promise<void> {
  try {
    const result = audio.play() as Promise<void> | undefined
    return result && typeof result.then === 'function' ? result : Promise.resolve()
  } catch (err) {
    return Promise.reject(err)
  }
}

export function useAnswerAudio(options: AnswerAudioOptions = {}) {
  const [state, setState] = useState<AnswerAudioState>('idle')
  const [segmentCount, setSegmentCount] = useState(0)
  const stateRef = useRef<AnswerAudioState>('idle')
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const urlsRef = useRef<(string | undefined)[]>([])
  const totalRef = useRef(0)
  const completeRef = useRef(false)
  const indexRef = useRef(0)

  const optionsRef = useRef(options)
  useEffect(() => {
    optionsRef.current = options
  })

  const update = useCallback((next: AnswerAudioState) => {
    if (stateRef.current === next) return
    stateRef.current = next
    setState(next)
    optionsRef.current.onChange?.(next)
  }, [])

  // The media 'ended' listener is attached once, so it calls the latest advance() via a ref.
  const advanceRef = useRef<() => void>(() => {})

  const getAudio = useCallback((): HTMLAudioElement => {
    if (!audioRef.current) {
      const audio = new Audio()
      audio.preload = 'auto'
      const isCurrent = () => audio.src === urlsRef.current[indexRef.current]
      audio.addEventListener('ended', () => {
        if (isCurrent()) advanceRef.current()
      })
      audio.addEventListener('error', () => {
        // A broken segment is skipped; the rest of the answer still plays.
        if (isCurrent()) advanceRef.current()
      })
      audioRef.current = audio
    }
    return audioRef.current
  }, [])

  const playIndex = useCallback(
    (index: number) => {
      const url = urlsRef.current[index]
      if (!url) return
      indexRef.current = index
      const audio = getAudio()
      audio.src = url
      update('playing')
      safePlay(audio).catch(() => {
        update('paused')
        optionsRef.current.onBlocked?.()
      })
    },
    [getAudio, update],
  )

  const advance = useCallback(() => {
    let next = indexRef.current + 1
    // Skip segments that will never arrive (failed on the server).
    while (completeRef.current && next < totalRef.current && !urlsRef.current[next]) next++
    if (next >= totalRef.current) {
      indexRef.current = Math.max(0, totalRef.current - 1)
      update('ended')
    } else if (urlsRef.current[next]) {
      playIndex(next)
    } else {
      indexRef.current = next
      update('waiting')
    }
  }, [playIndex, update])

  useEffect(() => {
    advanceRef.current = advance
  })

  const clear = useCallback(() => {
    audioRef.current?.pause()
    urlsRef.current.forEach((url) => url && URL.revokeObjectURL(url))
    urlsRef.current = []
    totalRef.current = 0
    completeRef.current = false
    indexRef.current = 0
    setSegmentCount(0)
  }, [])

  /** A new answer with `total` segments is coming. Replaces the previous answer's audio. */
  const begin = useCallback(
    (total: number) => {
      clear()
      totalRef.current = total
      update(total > 0 ? 'waiting' : 'idle')
    },
    [clear, update],
  )

  const add = useCallback(
    (index: number, blob: Blob) => {
      if (index < 0 || index >= totalRef.current || urlsRef.current[index]) return
      urlsRef.current[index] = URL.createObjectURL(blob)
      setSegmentCount((n) => n + 1)
      if (stateRef.current === 'waiting' && index === indexRef.current) playIndex(index)
    },
    [playIndex],
  )

  /** No more segments will arrive for this answer (finished, or failed part-way). */
  const finish = useCallback(() => {
    completeRef.current = true
    if (stateRef.current !== 'waiting') return
    if (!urlsRef.current.some(Boolean)) {
      update('idle')
      return
    }
    indexRef.current -= 1
    advance()
  }, [advance, update])

  const pause = useCallback(() => {
    if (stateRef.current !== 'playing') return false
    audioRef.current?.pause()
    update('paused')
    return true
  }, [update])

  // Spoken guidance takes the floor: pause a playing answer so two voices never overlap.
  useEffect(() => {
    const onGuide = () => void pause()
    window.addEventListener('myetsi:guide-speaking', onGuide)
    return () => window.removeEventListener('myetsi:guide-speaking', onGuide)
  }, [pause])

  const resume = useCallback(() => {
    if (stateRef.current !== 'paused' || !audioRef.current) return false
    update('playing')
    safePlay(audioRef.current).catch(() => update('paused'))
    return true
  }, [update])

  const repeat = useCallback(() => {
    if (!urlsRef.current[0] && !urlsRef.current.some(Boolean)) return false
    const first = urlsRef.current.findIndex(Boolean)
    playIndex(first)
    return true
  }, [playIndex])

  /** Pause/resume; after the end (or a stop) it plays the answer again. */
  const toggle = useCallback(() => {
    if (stateRef.current === 'playing') return pause()
    if (stateRef.current === 'paused') return resume()
    if (stateRef.current === 'ended' || stateRef.current === 'stopped') return repeat()
    return false
  }, [pause, resume, repeat])

  const stop = useCallback(() => {
    const current = stateRef.current
    if (current === 'idle' || current === 'ended' || current === 'stopped') return false
    audioRef.current?.pause()
    update(urlsRef.current.some(Boolean) ? 'stopped' : 'idle')
    return true
  }, [update])

  /** Forget the current answer's audio entirely (e.g. new conversation). */
  const reset = useCallback(() => {
    clear()
    update('idle')
  }, [clear, update])

  /** Call inside a click/key handler: lets mobile browsers play the answer later. */
  const unlock = useCallback(() => {
    const audio = getAudio()
    if (stateRef.current === 'playing') return
    audio.src = SILENT_WAV
    safePlay(audio)
      .then(() => audio.pause())
      .catch(() => {})
  }, [getAudio])

  useEffect(
    () => () => {
      audioRef.current?.pause()
      urlsRef.current.forEach((url) => url && URL.revokeObjectURL(url))
    },
    [],
  )

  return {
    state,
    hasAudio: segmentCount > 0,
    begin,
    add,
    finish,
    pause,
    resume,
    toggle,
    repeat,
    stop,
    reset,
    unlock,
  }
}
