/**
 * Whether earcons (short recording start/stop/error sounds) play. On by default; signed-in
 * students can turn them off in Settings (profile.sound_cues). Kept apart from earcons.ts so
 * tests that mock the sounds still get the real switch.
 */
let enabled = true

export function setSoundCuesEnabled(value: boolean): void {
  enabled = value
}

export function soundCuesEnabled(): boolean {
  return enabled
}
