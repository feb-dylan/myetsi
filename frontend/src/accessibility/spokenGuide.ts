/**
 * Spoken guidance for blind students who do not use a screen reader.
 *
 * When the guide is on, the website introduces each page and says what the control
 * that just received focus is ("Learn by voice. Press Enter to open it."), and
 * confirms choices ("Subject: Biology."). The control's role ("link", "button", …)
 * is not announced: the name plus the action to use it already say everything, and
 * shorter phrases cost less of the shared TTS quota. Text is built from the visible
 * labels, so it speaks the website language (Burmese or English) with the matching
 * voice — switch the website language in the header for English guidance.
 *
 * It never reads page content: answers, summaries and quiz questions are spoken by the
 * study voice on their own pages.
 *
 * Burmese strings need native-speaker review.
 */
import type { TFunction } from 'i18next'

import { readStorage, writeStorage } from '../services/preferences'

export const GUIDE_STORAGE_KEY = 'myetsi.spokenGuide'

const listeners = new Set<() => void>()
let enabled: boolean | null = null

/** Guidance is on by default for students; automated tests keep it off unless they opt in. */
function readSetting(): boolean {
  if (import.meta.env.MODE === 'test') return readStorage(GUIDE_STORAGE_KEY) === 'true'
  return readStorage(GUIDE_STORAGE_KEY) !== 'false'
}

export function guideEnabled(): boolean {
  if (enabled === null) enabled = readSetting()
  return enabled
}

export function setGuideEnabled(next: boolean): void {
  enabled = next
  writeStorage(GUIDE_STORAGE_KEY, String(next))
  listeners.forEach((listener) => listener())
}

export function subscribeGuideSetting(listener: () => void): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

const PAGE_INTRO_KEYS: Array<[RegExp, string]> = [
  [/^\/$/, 'home'],
  [/^\/learn\/?$/, 'learn'],
  [/^\/study\/?$/, 'study'],
  [/^\/history\/[^/]+\/?$/, 'conversation'],
  [/^\/history\/?$/, 'history'],
  [/^\/settings\/?$/, 'settings'],
  [/^\/login\/?$/, 'login'],
  [/^\/register\/?$/, 'register'],
  [/^\/library\/?$/, 'library'],
]

/** The i18n key of the introduction for this page. */
export function pageIntroKey(pathname: string): string {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname
  const match = PAGE_INTRO_KEYS.find(([pattern]) => pattern.test(path))
  return `guide.intro.${match?.[1] ?? 'notFound'}`
}

function collapse(text: string): string {
  return text.replace(/\s+/g, ' ').trim()
}

function textOf(element: Element | null): string {
  return element ? collapse(element.textContent ?? '') : ''
}

function labelledByText(element: Element): string {
  const ids = element.getAttribute('aria-labelledby')
  if (!ids) return ''
  return collapse(
    ids
      .split(/\s+/)
      .map((id) => textOf(document.getElementById(id)))
      .filter(Boolean)
      .join(' '),
  )
}

function labelText(element: Element): string {
  const labels = (element as HTMLInputElement).labels
  return labels && labels.length > 0 ? textOf(labels[0]) : ''
}

/** The name a screen reader would announce: aria-label, aria-labelledby, <label>, or text. */
export function elementName(element: Element): string {
  const aria = collapse(element.getAttribute('aria-label') ?? '')
  if (aria) return aria
  const labelledBy = labelledByText(element)
  if (labelledBy) return labelledBy
  const label = labelText(element)
  if (label) return label
  if (element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement) {
    const placeholder = collapse(element.placeholder ?? '')
    if (placeholder) return placeholder
  }
  return textOf(element) || collapse(element.getAttribute('title') ?? '')
}

function isUnavailable(element: Element): boolean {
  return (
    element.getAttribute('aria-disabled') === 'true' ||
    (element as HTMLButtonElement).disabled === true
  )
}

/**
 * Key names as a Burmese student is taught them (user decision, 2026-12-12):
 * Alt+Shift+R is spoken "အောတား ပလပ် ရှစ် ပလပ် အာ". The aria-keyshortcuts attribute
 * itself keeps the standard Latin tokens for screen readers.
 */
const BURMESE_KEY_NAMES: Record<string, string> = {
  Alt: 'အောတား',
  Shift: 'ရှစ်',
  Control: 'ကွန်ထရိုလ်',
  Meta: 'မက်တာ',
  R: 'အာ',
  P: 'ပီ',
  A: 'အေ',
  L: 'အယ်လ်',
  I: 'အိုင်',
  S: 'အက်စ်',
}

function burmeseShortcut(keys: string): string {
  return keys
    .split('+')
    .map((key) => BURMESE_KEY_NAMES[key] ?? key)
    .join(' ပလပ် ')
}

function shortcutSuffix(element: Element, t: TFunction, language: 'my' | 'en'): string {
  const keys = element.getAttribute('aria-keyshortcuts')
  if (!keys) return ''
  const spoken = language === 'my' ? burmeseShortcut(keys) : keys
  return ` ${t('guide.shortcut', { keys: spoken })}`
}

/**
 * What to say when this control receives focus, or null when it needs no description
 * (page headings are covered by the page introduction; plain text is read by the reader).
 */
export function describeFocus(
  element: Element,
  t: TFunction,
  language: 'my' | 'en' = 'en',
): string | null {
  if (!(element instanceof HTMLElement)) return null
  if (element.closest('[aria-hidden="true"]')) return null
  // Programmatic focus targets: the page heading gets the page introduction instead.
  if (element.matches('[data-page-heading]') || /^H[1-6]$/.test(element.tagName)) return null
  const name = elementName(element)
  if (!name) return null
  const shortcut = shortcutSuffix(element, t, language)

  if (element instanceof HTMLAnchorElement) {
    const current =
      element.getAttribute('aria-current') === 'page'
        ? ` ${t('guide.currentPage')}`
        : ` ${t('guide.hint.open')}`
    return `${name}.${current}${shortcut}`
  }

  if (element instanceof HTMLSelectElement) {
    const value = collapse(element.selectedOptions[0]?.textContent ?? '')
    const state = value ? ` ${value} ${t('guide.state.selected')}.` : ''
    return `${name}.${state} ${t('guide.hint.arrowsChange')}${shortcut}`
  }

  if (element instanceof HTMLInputElement) {
    switch (element.type) {
      case 'checkbox':
        return `${name}, ${
          element.checked ? t('guide.state.checked') : t('guide.state.notChecked')
        }. ${t('guide.hint.space')}${shortcut}`
      case 'radio':
        return `${name}, ${
          element.checked ? t('guide.state.selected') : t('guide.state.notSelected')
        }. ${t('guide.hint.arrowsSelect')}${shortcut}`
      case 'password':
        return `${name}. ${t('guide.hint.type')}${shortcut}`
      case 'file':
        return `${name}. ${t('guide.hint.use')}${shortcut}`
      case 'submit':
      case 'button':
        return `${name}. ${t('guide.hint.use')}${shortcut}`
      case 'hidden':
        return null
      default:
        return `${name}. ${t('guide.hint.type')}${shortcut}`
    }
  }

  if (element instanceof HTMLTextAreaElement) {
    return `${name}. ${t('guide.hint.type')}${shortcut}`
  }

  if (element instanceof HTMLButtonElement || element.getAttribute('role') === 'button') {
    const hint = isUnavailable(element) ? t('guide.state.unavailable') : t('guide.hint.use')
    return `${name}. ${hint}${shortcut}`
  }

  return null
}

/** Confirmation after a choice changes; null for controls that should stay quiet (typing). */
export function describeChange(element: Element, t: TFunction): string | null {
  if (!(element instanceof HTMLElement)) return null
  if (element instanceof HTMLSelectElement) {
    const name = elementName(element)
    const value = collapse(element.selectedOptions[0]?.textContent ?? '')
    return name && value ? t('guide.changed', { name, value }) : null
  }
  if (element instanceof HTMLInputElement) {
    if (element.type === 'checkbox') {
      const name = elementName(element)
      if (!name) return null
      return t('guide.changed', {
        name,
        value: element.checked ? t('guide.state.checked') : t('guide.state.notChecked'),
      })
    }
    if (element.type === 'radio') {
      const legend = element.closest('fieldset')?.querySelector('legend')
      const group = textOf(legend ?? null)
      const name = elementName(element)
      if (!name) return null
      return t('guide.changed', { name: group || name, value: name })
    }
  }
  return null
}
