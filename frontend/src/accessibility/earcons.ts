/**
 * Earcons: short non-speech sound cues generated with the Web Audio API (no audio files).
 *
 * A beep is instant and still works when the screen reader is muted or busy, so the
 * student knows exactly when recording begins and ends.
 */
import { soundCuesEnabled } from './soundCues'

interface Tone {
  freq: number
  ms: number
}

const PATTERNS = {
  start: [
    { freq: 660, ms: 90 },
    { freq: 880, ms: 130 },
  ], // rising: "go"
  stop: [
    { freq: 880, ms: 90 },
    { freq: 660, ms: 130 },
  ], // falling: "done"
  error: [{ freq: 220, ms: 280 }], // low buzz
} satisfies Record<string, Tone[]>

export type Earcon = keyof typeof PATTERNS

let context: AudioContext | null = null

function getContext(): AudioContext | null {
  const Ctor =
    window.AudioContext ??
    (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
  if (!Ctor) return null
  context ??= new Ctor()
  return context
}

/** Plays a cue and resolves when it has finished. Never throws: cues are an enhancement. */
export async function playEarcon(name: Earcon): Promise<void> {
  if (!soundCuesEnabled()) return // turned off in Settings
  try {
    const ac = getContext()
    if (!ac) return
    if (ac.state === 'suspended') await ac.resume()

    const begin = ac.currentTime
    let t = begin
    for (const { freq, ms } of PATTERNS[name]) {
      const duration = ms / 1000
      const osc = ac.createOscillator()
      const gain = ac.createGain()
      osc.type = 'sine'
      osc.frequency.value = freq
      // Short fade in/out avoids clicks.
      gain.gain.setValueAtTime(0.0001, t)
      gain.gain.exponentialRampToValueAtTime(0.25, t + 0.01)
      gain.gain.exponentialRampToValueAtTime(0.0001, t + duration)
      osc.connect(gain).connect(ac.destination)
      osc.start(t)
      osc.stop(t + duration)
      t += duration
    }
    const totalMs = (t - begin) * 1000
    await new Promise((resolve) => window.setTimeout(resolve, totalMs + 30))
  } catch {
    // Audio output unavailable: the live-region announcement still informs the student.
  }
}
