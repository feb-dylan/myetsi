import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'

import App from '../App'

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

describe('Home page', () => {
  it('introduces the app with an ordered list of 4 steps', () => {
    renderAt('/')
    expect(screen.getByRole('heading', { level: 1, name: 'MyETSI' })).toBeInTheDocument()
    const how = screen.getByRole('region', { name: 'အသုံးပြုပုံ' })
    expect(within(how).getAllByRole('listitem')).toHaveLength(4)
  })

  it('has a start link that goes to the learning page and focuses its heading', async () => {
    const user = userEvent.setup()
    renderAt('/')
    await user.click(screen.getByRole('link', { name: 'လေ့လာမှု စတင်ရန်' }))
    const heading = screen.getByRole('heading', { level: 1, name: 'အသံဖြင့် လေ့လာခြင်း' })
    expect(heading).toHaveFocus()
    expect(document.title).toBe('အသံဖြင့် လေ့လာခြင်း | MyETSI')
  })

  it('does not auto-play any audio', () => {
    const { container } = renderAt('/')
    expect(container.querySelector('audio[autoplay], video[autoplay]')).toBeNull()
  })
})

describe('Learning page', () => {
  it('has a heading, intro and a labelled voice-controls region', () => {
    renderAt('/learn')
    expect(screen.getByRole('heading', { level: 1, name: 'အသံဖြင့် လေ့လာခြင်း' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'အသံ ထိန်းချုပ်မှုများ' })).toBeInTheDocument()
  })
})

describe('Main navigation', () => {
  it('is a labelled nav landmark that marks the current page', () => {
    renderAt('/learn')
    const nav = screen.getByRole('navigation', { name: 'ပင်မ လမ်းညွှန်' })
    expect(within(nav).getByRole('link', { name: 'အသံဖြင့် လေ့လာရန်' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(within(nav).getByRole('link', { name: 'ပင်မစာမျက်နှာ' })).not.toHaveAttribute(
      'aria-current',
    )
  })

  it('is fully reachable by keyboard: skip link, then nav links', async () => {
    const user = userEvent.setup()
    renderAt('/')
    await user.tab()
    expect(screen.getByRole('link', { name: 'ပင်မအကြောင်းအရာသို့ ကျော်သွားရန်' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('link', { name: 'ပင်မစာမျက်နှာ' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('link', { name: 'အသံဖြင့် လေ့လာရန်' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('link', { name: 'အနှစ်ချုပ်နှင့် စာမေးပွဲ' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('link', { name: 'လေ့လာမှု စတင်ရန်' })).toHaveFocus()
  })
})
