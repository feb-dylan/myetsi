import { useEffect, useRef } from 'react'

/**
 * Page-level keyboard shortcuts.
 *
 * Shortcuts use Alt+Shift+<key> because single-letter keys are taken by screen readers
 * (NVDA/JAWS browse-mode quick navigation: R, P, S, ...) and WCAG 2.1.4 forbids
 * single-character shortcuts that cannot be turned off. Matching uses `event.code`
 * (physical key), so shortcuts also work with a Myanmar keyboard layout.
 * Escape (no modifiers) is the universal "stop".
 */
export type Modifiers = 'alt+shift' | 'none'

export interface Shortcut {
  /** KeyboardEvent.code, e.g. 'KeyR' or 'Escape'. */
  code: string
  modifiers: Modifiers
  /** Return false when the shortcut did nothing, so the key keeps its default behaviour. */
  handler: () => boolean | void
}

/** Values for aria-keyshortcuts and for the on-page help. */
export const SHORTCUTS = {
  record: 'Alt+Shift+R',
  play: 'Alt+Shift+P',
  replay: 'Alt+Shift+A',
  send: 'Alt+Shift+S',
  latestAnswer: 'Alt+Shift+L',
  guide: 'Alt+Shift+I',
  stop: 'Escape',
} as const

export function matchesShortcut(event: KeyboardEvent, shortcut: Shortcut): boolean {
  if (event.code !== shortcut.code) return false
  const { altKey, shiftKey, ctrlKey, metaKey } = event
  if (shortcut.modifiers === 'alt+shift') return altKey && shiftKey && !ctrlKey && !metaKey
  return !altKey && !shiftKey && !ctrlKey && !metaKey
}

export function useKeyboardShortcuts(shortcuts: Shortcut[]): void {
  const latest = useRef(shortcuts)
  useEffect(() => {
    latest.current = shortcuts
  })

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.repeat || event.defaultPrevented) return
      const shortcut = latest.current.find((s) => matchesShortcut(event, s))
      if (!shortcut) return
      if (shortcut.handler() !== false) event.preventDefault()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])
}
