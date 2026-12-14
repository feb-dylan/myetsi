import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it } from 'vitest'

import App from './App'
import i18n from './i18n'

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

describe('App skeleton', () => {
  afterEach(async () => {
    await i18n.changeLanguage('my')
  })

  it('renders the home page in Burmese by default', () => {
    renderAt('/')
    expect(screen.getByRole('heading', { level: 1, name: 'MyETSI' })).toBeInTheDocument()
    expect(screen.getByText('အသံဖြင့် လေ့လာနိုင်သော ဉာဏ်ရည်တု ဆရာ')).toBeInTheDocument()
  })

  it('shows a not-found page with a link home for unknown routes', () => {
    renderAt('/does-not-exist')
    expect(screen.getByRole('heading', { level: 1, name: 'စာမျက်နှာ မတွေ့ပါ' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'ပင်မစာမျက်နှာသို့ ပြန်သွားရန်' })).toHaveAttribute('href', '/')
  })

  it('switches to English and updates <html lang>', async () => {
    await i18n.changeLanguage('en')
    renderAt('/')
    expect(screen.getByText('An AI tutor you can learn with by voice')).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('en')
  })
})
