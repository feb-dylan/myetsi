import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'

import i18n from '../../i18n'
import { expectNoAxeViolations } from '../../test/axe'
import { HomePage } from './HomePage'

const t = (key: string) => i18n.t(key)

describe('HomePage', () => {
  it('shows the hero, action cards and steps accessibly', async () => {
    render(
      <MemoryRouter>
        <main>
          <HomePage />
        </main>
      </MemoryRouter>,
    )

    expect(screen.getByRole('heading', { level: 1, name: 'MyETSI' })).toBeInTheDocument()
    expect(screen.getByText(t('home.badge'))).toBeInTheDocument()
    expect(screen.getByText(t('home.intro'))).toBeInTheDocument()

    const start = screen.getByRole('link', { name: t('home.start') })
    expect(start).toHaveAttribute('href', '/learn')

    expect(
      screen.getByRole('link', { name: new RegExp(t('home.cards.learnTitle')) }),
    ).toHaveAttribute('href', '/learn')
    expect(
      screen.getByRole('link', { name: new RegExp(t('home.cards.studyTitle')) }),
    ).toHaveAttribute('href', '/study')
    // Guests get the free-account card instead of history/settings.
    expect(
      screen.getByRole('link', { name: new RegExp(t('home.cards.signInTitle')) }),
    ).toHaveAttribute('href', '/register')

    expect(screen.getByText(t('home.voiceHint'))).toBeInTheDocument()
    for (const step of ['step1', 'step2', 'step3', 'step4']) {
      expect(screen.getByText(t(`home.steps.${step}`))).toBeInTheDocument()
    }

    await expectNoAxeViolations()
  })
})
