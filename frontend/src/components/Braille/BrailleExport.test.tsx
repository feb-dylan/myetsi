import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { LiveAnnouncer } from '../../accessibility/LiveAnnouncer'
import i18n from '../../i18n'
import { expectNoAxeViolations } from '../../test/axe'
import { error, installFakeServer } from '../../test/fakeServer'
import { BrailleExport } from './BrailleExport'

vi.mock('../../accessibility/earcons', () => ({ playEarcon: vi.fn(() => Promise.resolve()) }))

const t = (key: string, params: Record<string, unknown> = {}) => i18n.t(key, params)

beforeEach(() => {
  vi.restoreAllMocks()
  vi.stubGlobal(
    'URL',
    Object.assign(URL, {
      createObjectURL: vi.fn(() => 'blob:braille'),
      revokeObjectURL: vi.fn(),
    }),
  )
})

describe('BrailleExport', () => {
  it('toggles contracted Burmese Grade 2 Braille and downloads .brf', async () => {
    const user = userEvent.setup()
    const server = installFakeServer({
      'POST /api/braille/translate': {
        status: 200,
        body: { unicode: '⠁⠃⠉', brf: 'ABC', language: 'my', contracted: true, pages: 1 },
      },
    })
    render(
      <>
        <main>
          <BrailleExport
            source={{
              kind: 'text',
              text: 'မြန်မာစာ',
              language: 'my',
              filenameBase: 'lesson-1',
            }}
          />
        </main>
        <LiveAnnouncer />
      </>,
    )

    const grade2 = screen.getByRole('checkbox', { name: t('braille.contracted') })
    expect(grade2).not.toBeChecked()
    await user.click(grade2)
    expect(grade2).toBeChecked()

    await user.click(screen.getByRole('button', { name: t('braille.downloadBrf') }))
    await waitFor(() => expect(server.callsTo('POST /api/braille/translate')).toHaveLength(1))
    expect(server.callsTo('POST /api/braille/translate')[0].body).toMatchObject({
      language: 'my',
      contracted: true,
    })
    expect(screen.getByText('⠁⠃⠉')).toBeInTheDocument()
    await expectNoAxeViolations()
  })

  it('previews Unicode Braille from a book and hides it on second click', async () => {
    const user = userEvent.setup()
    installFakeServer({
      'GET /api/braille/books/b1': {
        status: 200,
        body: { unicode: '⠓⠑⠇⠇⠕', brf: 'HELLO', language: 'en', contracted: false, pages: 2 },
      },
    })
    render(
      <>
        <BrailleExport
          source={{
            kind: 'book',
            bookId: 'b1',
            title: 'Biology',
            language: 'en',
            source: 'text',
          }}
        />
        <LiveAnnouncer />
      </>,
    )

    // English books do not show Burmese Grade 2 toggle.
    expect(screen.queryByRole('checkbox')).toBeNull()
    const toggle = screen.getByRole('button', { name: t('braille.showPreview') })
    await user.click(toggle)
    expect(await screen.findByText('⠓⠑⠇⠇⠕')).toBeInTheDocument()
    expect(screen.getByText(t('braille.pagesInfo', { pages: 2 }))).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: t('braille.hidePreview') }))
    expect(screen.queryByText('⠓⠑⠇⠇⠕')).toBeNull()
  })

  it('shows accessible error if Braille service fails', async () => {
    const user = userEvent.setup()
    installFakeServer({ 'POST /api/braille/translate': error(503, 'braille_unavailable') })
    render(
      <>
        <BrailleExport
          source={{ kind: 'text', text: 'Hello', language: 'en', filenameBase: 'test' }}
        />
        <LiveAnnouncer />
      </>,
    )

    await user.click(screen.getByRole('button', { name: t('braille.showPreview') }))
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(t('braille.failed')))
  })
})
