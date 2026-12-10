import { afterEach, describe, expect, it } from 'vitest'

import {
  describeChange,
  describeFocus,
  GUIDE_STORAGE_KEY,
  guideEnabled,
  pageIntroKey,
  setGuideEnabled,
} from './spokenGuide'
import i18n from '../i18n'

const t = i18n.getFixedT('en')

function render(html: string): HTMLElement {
  const host = document.createElement('div')
  host.innerHTML = html
  document.body.append(host)
  return host
}

afterEach(() => {
  document.body.innerHTML = ''
  setGuideEnabled(false)
  window.localStorage.clear()
})

describe('spoken guidance text', () => {
  it('describes links, buttons and choices with the key to use', () => {
    const host = render(`
      <a href="/learn">Learn by voice</a>
      <button type="button">Record</button>
      <select aria-label="Subject"><option>Burmese</option><option selected>Biology</option></select>
      <input type="checkbox" id="speak" checked /><label for="speak">Speak answers</label>
      <label><input type="radio" name="lang" checked /> English</label>
    `)
    const [link, button, select, checkbox] = Array.from(host.children) as HTMLElement[]
    const radio = host.querySelector('input[type="radio"]') as HTMLElement
    expect(describeFocus(link, t)).toBe('Learn by voice, link. Press Enter to open it.')
    expect(describeFocus(button, t)).toBe('Record, button. Press Enter to use it.')
    expect(describeFocus(select, t)).toBe(
      'Subject, combo box. Biology selected. Use the arrow keys to change it.',
    )
    expect(describeFocus(checkbox, t)).toBe(
      'Speak answers, checkbox, checked. Press Space to change it.',
    )
    expect(describeFocus(radio, t)).toBe(
      'English, radio button, selected. Use the arrow keys to choose.',
    )
  })

  it('mentions the current page and the keyboard shortcut', () => {
    const link = render('<a href="/" aria-current="page" aria-keyshortcuts="Alt+Shift+I">Home</a>')
      .firstElementChild as Element
    expect(describeFocus(link, t)).toBe(
      'Home, link. This is the current page. Shortcut Alt+Shift+I.',
    )
  })

  it('stays quiet for page headings and hidden text', () => {
    const host = render(`
      <h1 data-page-heading="true" tabindex="-1">Learn by voice</h1>
      <div aria-hidden="true"><button>Hidden</button></div>
      <p tabindex="-1">Plain paragraph</p>
    `)
    expect(describeFocus(host.children[0], t)).toBeNull()
    expect(describeFocus(host.querySelector('button') as Element, t)).toBeNull()
    expect(describeFocus(host.children[2], t)).toBeNull()
  })

  it('confirms a changed choice but not typing', () => {
    const host = render(`
      <select aria-label="Answer language"><option>Burmese</option><option selected>English</option></select>
      <input type="checkbox" aria-label="Speak answers" checked />
      <input type="text" aria-label="Question" value="What is gravity?" />
    `)
    const select = host.children[0]
    expect(describeChange(select, t)).toBe('Answer language: English.')
    expect(describeChange(host.children[1], t)).toBe('Speak answers: checked.')
    expect(describeChange(host.children[2], t)).toBeNull()
  })

  it('gives every page a short introduction', () => {
    expect(pageIntroKey('/')).toBe('guide.intro.home')
    expect(pageIntroKey('/learn')).toBe('guide.intro.learn')
    expect(pageIntroKey('/learn/')).toBe('guide.intro.learn')
    expect(pageIntroKey('/history/c1')).toBe('guide.intro.conversation')
    expect(pageIntroKey('/history')).toBe('guide.intro.history')
    expect(pageIntroKey('/something')).toBe('guide.intro.notFound')
  })

  it('is off in automated tests unless a test turns it on, and remembers the choice', () => {
    expect(guideEnabled()).toBe(false)
    setGuideEnabled(true)
    expect(window.localStorage.getItem(GUIDE_STORAGE_KEY)).toBe('true')
    setGuideEnabled(false)
    expect(window.localStorage.getItem(GUIDE_STORAGE_KEY)).toBe('false')
  })
})
