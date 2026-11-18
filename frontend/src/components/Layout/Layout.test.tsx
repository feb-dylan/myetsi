import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'

import App from '../../App'

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

describe('Layout accessibility', () => {
  it('has the skip link as the first Tab stop, pointing at <main>', async () => {
    const user = userEvent.setup()
    renderAt('/')
    await user.tab()
    const skip = screen.getByRole('link', { name: 'ပင်မအကြောင်းအရာသို့ ကျော်သွားရန်' })
    expect(skip).toHaveFocus()
    expect(skip).toHaveAttribute('href', '#main-content')
    expect(screen.getByRole('main')).toHaveAttribute('id', 'main-content')
    expect(screen.getByRole('main')).toHaveAttribute('tabindex', '-1')
  })

  it('has banner and main landmarks and exactly one h1', () => {
    renderAt('/')
    expect(screen.getByRole('banner')).toBeInTheDocument()
    expect(screen.getByRole('main')).toBeInTheDocument()
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
  })

  it('does not steal focus on first load', () => {
    renderAt('/')
    expect(document.body).toHaveFocus()
  })

  it('moves focus to the new page h1 after navigation', async () => {
    const user = userEvent.setup()
    renderAt('/missing')
    await user.click(screen.getByRole('link', { name: 'ပင်မစာမျက်နှာသို့ ပြန်သွားရန်' }))
    expect(screen.getByRole('heading', { level: 1, name: 'MyETSI' })).toHaveFocus()
  })

  it('sets a descriptive document title per page', () => {
    renderAt('/')
    expect(document.title).toBe('ပင်မစာမျက်နှာ | MyETSI')
  })

  it('renders the live announcer regions', () => {
    renderAt('/')
    expect(screen.getByRole('status')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toBeInTheDocument()
  })
})
