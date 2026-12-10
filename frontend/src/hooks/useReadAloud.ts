import { useCallback, useEffect, useRef } from 'react'

import { synthesizeSpeech, type AnswerLanguage } from '../services/api'
import { stopGuideVoice } from '../services/guideVoice'
import type { AudioSink } from './useLearningSession'

/**
 * Reads text aloud in the Burmese or English voice: each segment is turned into speech on
 * the server and played through the answer audio (so Pause, Repeat and Stop work as on the
 * learning page). The first segment plays while later ones are still being made.
 *
 * Starting a new reading cancels the previous one.
 */
export function useReadAloud(audio: AudioSink, onError?: () => void) {
  const controllerRef = useRef<AbortController | null>(null)
  const onErrorRef = useRef(onError)
  useEffect(() => {
    onErrorRef.current = onError
  })

  const cancel = useCallback(() => {
    controllerRef.current?.abort()
    controllerRef.current = null
  }, [])

  useEffect(() => cancel, [cancel])

  // Spoken guidance takes the floor: stop reading so two voices never overlap.
  useEffect(() => {
    const onGuide = () => cancel()
    window.addEventListener('myetsi:guide-speaking', onGuide)
    return () => window.removeEventListener('myetsi:guide-speaking', onGuide)
  }, [cancel])

  /** Resolves when every segment was made (or false when it failed or was cancelled). */
  const read = useCallback(
    async (segments: string[], language: AnswerLanguage): Promise<boolean> => {
      cancel()
      // Study text owns the voice now: cancel guidance so it does not compete for the
      // single TTS slot (which would delay these segments) or talk over the reading.
      stopGuideVoice()
      const controller = new AbortController()
      controllerRef.current = controller
      const pieces = segments.filter((s) => s.trim())
      audio.begin(pieces.length)
      for (let i = 0; i < pieces.length; i++) {
        try {
          const blob = await synthesizeSpeech(pieces[i], language, { signal: controller.signal })
          if (controller.signal.aborted) return false
          audio.add(i, blob)
        } catch {
          if (controller.signal.aborted) return false
          audio.finish()
          onErrorRef.current?.()
          return false
        }
      }
      if (controller.signal.aborted) return false
      audio.finish()
      return true
    },
    [audio, cancel],
  )

  return { read, cancel }
}

/** Split text into short pieces for the voice (sentence ends; Burmese ။ or . ? !). */
export function splitForSpeech(text: string, maxChars = 200): string[] {
  const sentences = text
    .split(/(?<=[။.?!])\s+|\n+/)
    .map((s) => s.trim())
    .filter(Boolean)
  const out: string[] = []
  for (const sentence of sentences) {
    const last = out.length - 1
    if (last >= 0 && out[last].length + sentence.length + 1 <= maxChars && out[last].length < 40) {
      out[last] = `${out[last]} ${sentence}`
    } else {
      out.push(sentence)
    }
  }
  return out
}
