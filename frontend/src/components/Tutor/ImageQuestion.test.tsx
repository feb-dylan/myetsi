import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { LiveAnnouncer } from '../../accessibility/LiveAnnouncer'
import i18n from '../../i18n'
import { expectNoAxeViolations } from '../../test/axe'
import { error, installFakeServer } from '../../test/fakeServer'
import { ImageQuestion } from './ImageQuestion'

vi.mock('../../accessibility/earcons', () => ({ playEarcon: vi.fn(() => Promise.resolve()) }))

const t = (key: string, params: Record<string, unknown> = {}) => i18n.t(key, params)

function renderImageQuestion(
  onAsk = vi.fn<(question: string) => Promise<boolean>>(async () => true),
  onExtracted = vi.fn<(text: string) => void>(),
) {
  return {
    onAsk,
    onExtracted,
    ...render(
      <>
        <main>
          <ImageQuestion language="my" onAsk={onAsk} onExtracted={onExtracted} />
        </main>
        <LiveAnnouncer />
      </>,
    ),
  }
}

beforeEach(() => {
  vi.restoreAllMocks()
})

describe('ImageQuestion (Computer Vision / OCR)', () => {
  it('asks for a file and focuses input when submitted empty', async () => {
    const user = userEvent.setup()
    renderImageQuestion()
    await user.click(screen.getByRole('button', { name: t('imageOcr.explainButton') }))
    expect(screen.getByText(t('imageOcr.errors.noFile'))).toBeInTheDocument()
    expect(screen.getByLabelText(t('imageOcr.label'))).toHaveFocus()
    await expectNoAxeViolations()
  })

  it('extracts text and sends it to the tutor on Explain', async () => {
    const user = userEvent.setup()
    const server = installFakeServer({
      'POST /api/ocr/extract': {
        status: 200,
        body: {
          text: 'ဆဲလ်သည် သက်ရှိတို့၏ အခြေခံယူနစ် ဖြစ်သည်။',
          language: 'my',
          processing_ms: 900,
          engine: 'tesseract',
        },
      },
    })
    const onAsk = vi.fn<(question: string) => Promise<boolean>>(async () => true)
    renderImageQuestion(onAsk)
    const file = new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], 'page.png', {
      type: 'image/png',
    })
    await user.upload(screen.getByLabelText(t('imageOcr.label')), file)
    await user.click(screen.getByRole('button', { name: t('imageOcr.explainButton') }))

    await waitFor(() => expect(onAsk).toHaveBeenCalledTimes(1))
    expect(onAsk.mock.calls[0][0]).toContain('ဆဲလ်သည် သက်ရှိတို့၏ အခြေခံယူနစ်')
    expect(server.callsTo('POST /api/ocr/extract')).toHaveLength(1)
    // The extracted text itself is not displayed; only the tutor's response is shown.
    expect(screen.queryByText('ဓာတ်ပုံမှ ဖတ်ရသော စာသား')).not.toBeInTheDocument()
    expect(screen.queryByText('ဆဲလ်သည် သက်ရှိတို့၏ အခြေခံယူနစ် ဖြစ်သည်။')).not.toBeInTheDocument()
  })

  it('copies extracted text into the question box when requested', async () => {
    const user = userEvent.setup()
    installFakeServer({
      'POST /api/ocr/extract': {
        status: 200,
        body: {
          text: 'Photosynthesis converts light energy.',
          language: 'en',
          processing_ms: 800,
          engine: 'tesseract',
        },
      },
    })
    const onExtracted = vi.fn()
    renderImageQuestion(undefined, onExtracted)
    const file = new File([new Uint8Array([0xff, 0xd8, 0xff])], 'page.jpg', { type: 'image/jpeg' })
    await user.upload(screen.getByLabelText(t('imageOcr.label')), file)
    await user.click(screen.getByRole('button', { name: t('imageOcr.copyButton') }))

    await waitFor(() =>
      expect(onExtracted).toHaveBeenCalledWith('Photosynthesis converts light energy.'),
    )
  })

  it('announces OCR errors cleanly and focuses the error message', async () => {
    const user = userEvent.setup()
    installFakeServer({ 'POST /api/ocr/extract': error(422, 'bad_image') })
    renderImageQuestion()
    const file = new File([new Uint8Array([1, 2, 3])], 'broken.png', { type: 'image/png' })
    await user.upload(screen.getByLabelText(t('imageOcr.label')), file)
    await user.click(screen.getByRole('button', { name: t('imageOcr.explainButton') }))

    const err = await screen.findByText(t('imageOcr.errors.bad_image'))
    await waitFor(() => expect(err).toHaveFocus())
  })
})
