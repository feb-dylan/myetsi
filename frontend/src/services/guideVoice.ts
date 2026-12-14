/**
 * Turns guidance text into speech and plays it through one audio element.
 *
 * Short phrases repeat a lot ("Learn by voice, link."), so each one is synthesized once
 * and then replayed from memory. Starting a new phrase cancels the previous one, and the
 * page's answer audio is paused so two voices never talk at once.
 *
 * Browsers block sound until the student has pressed a key or tapped: if the first phrase
 * cannot play, it is spoken on the first key press or tap instead.
 */
import { ApiError, synthesizeSpeech } from './api'

export type GuideLanguage = 'my' | 'en'

const CACHE_LIMIT = 100
const cache = new Map<string, Blob>()
let audio: HTMLAudioElement | null = null
let controller: AbortController | null = null
let objectUrl: string | null = null
let retry: { text: string; language: GuideLanguage } | null = null
let unlockArmed = false
/**
 * The server allows 60 syntheses/min per client and guidance phrases are the main user.
 * After a 429, skip new phrases until the window passes instead of firing a request on
 * every Tab stop (each one would be refused). Cached phrases still play during cooldown.
 */
let cooldownUntil = 0

function getAudio(): HTMLAudioElement | null {
  if (typeof Audio === 'undefined') return null
  if (!audio) {
    audio = new Audio()
    audio.preload = 'auto'
  }
  return audio
}

export function stopGuideVoice(): void {
  controller?.abort()
  controller = null
  retry = null
  audio?.pause()
}

function remember(text: string, language: GuideLanguage, blob: Blob): void {
  cache.set(`${language}:${text}`, blob)
  if (cache.size > CACHE_LIMIT) {
    const oldest = cache.keys().next().value
    if (oldest !== undefined) cache.delete(oldest)
  }
}

/** Sound was blocked before any interaction: speak the pending phrase on the first gesture. */
function armUnlock(): void {
  if (unlockArmed) return
  unlockArmed = true
  const onGesture = () => {
    document.removeEventListener('keydown', onGesture, true)
    document.removeEventListener('pointerdown', onGesture, true)
    unlockArmed = false
    const pending = retry
    retry = null
    if (pending) void play(pending.text, pending.language)
  }
  document.addEventListener('keydown', onGesture, true)
  document.addEventListener('pointerdown', onGesture, true)
}

async function playBlob(text: string, language: GuideLanguage, blob: Blob): Promise<void> {
  const element = getAudio()
  if (!element) return
  if (objectUrl) URL.revokeObjectURL(objectUrl)
  objectUrl = URL.createObjectURL(blob)
  element.src = objectUrl
  // Do not talk over a spoken answer: pages pause their own audio on this event.
  window.dispatchEvent(new Event('myetsi:guide-speaking'))
  try {
    await element.play()
    retry = null
  } catch {
    retry = { text, language }
    armUnlock()
  }
}

async function play(text: string, language: GuideLanguage): Promise<boolean> {
  const element = getAudio()
  if (!element) return false
  // A new phrase always replaces the old one, whether it was still being made or playing.
  controller?.abort()
  controller = null
  element.pause()

  let blob = cache.get(`${language}:${text}`)
  if (!blob) {
    if (Date.now() < cooldownUntil) return false
    const current = new AbortController()
    controller = current
    try {
      blob = await synthesizeSpeech(text, language, {
        signal: current.signal,
        timeoutMs: 30_000,
      })
    } catch (err) {
      if (err instanceof ApiError && err.code === 'rate_limited') {
        cooldownUntil = Date.now() + (err.retryAfterSeconds ?? 30) * 1000
      }
      return false
    }
    if (current.signal.aborted) return false
    if (controller === current) controller = null
    remember(text, language, blob)
  }

  await playBlob(text, language, blob)
  return true
}

/** Speak one guidance phrase (fire and forget). */
export function speakGuide(text: string, language: GuideLanguage): void {
  const clean = text.trim()
  if (!clean) return
  void play(clean, language)
}

/**
 * Speak and report success — for confirmations that must be heard in a specific
 * language's voice (e.g. "you switched to English" spoken by the English voice),
 * where the caller falls back to a live-region announcement when speech fails.
 */
export async function speakGuideNow(text: string, language: GuideLanguage): Promise<boolean> {
  const clean = text.trim()
  if (!clean) return false
  return play(clean, language)
}
