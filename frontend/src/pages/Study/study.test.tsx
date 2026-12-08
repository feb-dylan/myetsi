import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import App from '../../App'
import type { Book } from '../../services/library'
import { SPEAK_STORAGE_KEY } from '../../services/preferences'
import { expectNoAxeViolations } from '../../test/axe'
import { error, installFakeServer, ME_GUEST, ME_SIGNED_IN, STUDENT } from '../../test/fakeServer'
import { dispatchQuizAnswer } from '../../services/voiceCommands'
import { installMediaMocks } from '../../test/mediaMocks'

vi.mock('../../accessibility/earcons', () => ({ playEarcon: vi.fn(() => Promise.resolve()) }))

const EN_BOOK: Book = {
  id: 'b-en',
  title: 'Biology (English)',
  grade: 12,
  subject: 'biology',
  language: 'en',
  status: 'ready',
  parts_total: 2,
  parts_ready: 2,
  chapters: [{ name: 'Chapter 2 Molecular Biology', parts: 2, parts_ready: 2, questions: 6 }],
}
const MY_BOOK: Book = {
  ...EN_BOOK,
  id: 'b-my',
  title: 'ဇီဝဗေဒ',
  language: 'my',
  status: 'working',
  parts_ready: 1,
  chapters: [{ name: 'အခန်း (၂)', parts: 2, parts_ready: 1, questions: 3 }],
}

const QUESTION = {
  id: 'q1',
  question: 'Which base pairs with adenine in DNA?',
  options: ['Guanine', 'Thymine', 'Cytosine', 'Uracil'],
  page: 23,
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

function studyServer(extra: Record<string, unknown> = {}) {
  return installFakeServer({
    'GET /api/students/me': ME_GUEST,
    'GET /api/library/books': {
      status: 200,
      body: { books: [EN_BOOK, MY_BOOK], can_manage: false },
    },
    'GET /api/library/books/b-en/summary': {
      status: 200,
      body: {
        book_id: 'b-en',
        title: EN_BOOK.title,
        language: 'en',
        parts: [
          {
            id: 'p1',
            chapter: 'Chapter 2 Molecular Biology',
            first_page: 22,
            last_page: 24,
            summary: 'DNA is a double helix.',
            segments: ['DNA is a double helix.'],
          },
        ],
      },
    },
    'GET /api/library/books/b-en/quiz': {
      status: 200,
      body: { book_id: 'b-en', title: EN_BOOK.title, language: 'en', questions: [QUESTION] },
    },
    'POST /api/speech/synthesize': { status: 200, body: {} },
    ...(extra as Record<string, never>),
  })
}

beforeEach(() => {
  window.localStorage.clear()
  window.localStorage.setItem(SPEAK_STORAGE_KEY, 'false')
  // The student asks in English, so the English book is chosen first.
  window.localStorage.setItem('myetsi.answerLanguage', 'en')
})

describe('Study page', () => {
  it('lists books with their language and preparation progress; unfinished parts are noted', async () => {
    studyServer()
    renderAt('/study')
    const english = await screen.findByRole('radio', { name: 'Biology (English)' })
    expect(english).toBeChecked() // the first ready book
    expect(screen.getByText(/Still being prepared|ပြင်ဆင်နေဆဲ/)).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'အခန်း' })).toBeInTheDocument()
    await expectNoAxeViolations()
  })

  it('shows the summary in the book language and moves focus to its heading', async () => {
    const user = userEvent.setup()
    studyServer()
    renderAt('/study')
    await user.click(await screen.findByRole('button', { name: 'အနှစ်ချုပ် နားထောင်ရန်' }))
    const heading = await screen.findByRole('heading', { name: /Biology \(English\)/ })
    await waitFor(() => expect(heading).toHaveFocus())
    expect(screen.getByText('DNA is a double helix.')).toHaveAttribute('lang', 'en')
    expect(screen.getByText(/စာမျက်နှာ 22–24/)).toBeInTheDocument()
  })

  it('answers by voice through the big button transcript (answer words, no quiz recorder)', async () => {
    const user = userEvent.setup()
    const server = studyServer({
      'POST /api/library/quiz/q1/answer': {
        status: 200,
        body: {
          understood: true,
          chosen_index: 1,
          correct: true,
          correct_index: 1,
          correct_option: 'Thymine',
          explanation: 'Adenine pairs with thymine by two hydrogen bonds.',
          page: 23,
          last_page: 23,
        },
      },
    })
    renderAt('/study')
    await user.click(await screen.findByRole('button', { name: 'စာမေးပွဲ ဖြေရန်' }))
    await screen.findByRole('heading', { name: 'မေးခွန်း 1 / 1' })
    // The quiz has no recorder of its own; the big bottom button feeds answers here.
    expect(screen.queryByRole('button', { name: 'အသံဖမ်းရန်' })).not.toBeInTheDocument()
    act(() => {
      dispatchQuizAnswer('Thymine')
    })
    expect(await screen.findByTestId('quiz-feedback')).toBeInTheDocument()
    expect(server.callsTo('POST /api/library/quiz/q1/answer')[0].body).toEqual({
      text: 'Thymine',
    })
  })

  it('reads the summary aloud in the English voice when spoken reading is on', async () => {
    installMediaMocks()
    window.localStorage.setItem(SPEAK_STORAGE_KEY, 'true')
    const user = userEvent.setup()
    const server = studyServer()
    renderAt('/study')
    await user.click(await screen.findByRole('button', { name: 'အနှစ်ချုပ် နားထောင်ရန်' }))
    await waitFor(() => expect(server.callsTo('POST /api/speech/synthesize').length).toBe(3))
    const bodies = server.callsTo('POST /api/speech/synthesize').map((c) => c.body)
    expect(bodies[0]).toEqual({
      text: 'Here is the summary of Biology (English).',
      language: 'en',
    })
    expect(bodies[1]).toEqual({ text: 'Pages 22 to 24.', language: 'en' })
    expect(bodies[2]).toEqual({ text: 'DNA is a double helix.', language: 'en' })
  })

  it('quiz: a wrong answer shows the right one, why, and the page; then the score', async () => {
    const user = userEvent.setup()
    const server = studyServer({
      'POST /api/library/quiz/q1/answer': {
        status: 200,
        body: {
          understood: true,
          chosen_index: 0,
          correct: false,
          correct_index: 1,
          correct_option: 'Thymine',
          explanation: 'Adenine pairs with thymine by two hydrogen bonds.',
          page: 22,
          last_page: 24,
        },
      },
    })
    renderAt('/study')
    await user.click(await screen.findByRole('button', { name: 'စာမေးပွဲ ဖြေရန်' }))
    const heading = await screen.findByRole('heading', { name: 'မေးခွန်း 1 / 1' })
    await waitFor(() => expect(heading).toHaveFocus())
    const choices = within(screen.getByRole('list', { name: 'အဖြေ ရွေးချယ်စရာများ' }))
    await user.click(choices.getByRole('button', { name: /A\. Guanine/ }))
    expect(server.callsTo('POST /api/library/quiz/q1/answer')[0].body).toEqual({ index: 0 })

    const feedback = await screen.findByTestId('quiz-feedback')
    await waitFor(() => expect(feedback).toHaveFocus())
    expect(feedback).toHaveTextContent('The right answer is B: Thymine')
    expect(feedback).toHaveTextContent('two hydrogen bonds')
    expect(feedback).toHaveTextContent('စာမျက်နှာ 22 မှ 24 အထိ')
    expect(choices.getByRole('button', { name: /B\. Thymine.*အဖြေမှန်/ })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'ရလဒ် ကြည့်ရန်' }))
    const score = await screen.findByRole('heading', { name: '1 ခုအနက် 0 ခု မှန်ပါသည်' })
    await waitFor(() => expect(score).toHaveFocus())
  })

  it('quiz: Alt+Shift+2 chooses the second answer', async () => {
    const user = userEvent.setup()
    const server = studyServer({
      'POST /api/library/quiz/q1/answer': {
        status: 200,
        body: {
          understood: true,
          chosen_index: 1,
          correct: true,
          correct_index: 1,
          correct_option: 'Thymine',
          explanation: 'Adenine pairs with thymine.',
          page: 23,
          last_page: 23,
        },
      },
    })
    renderAt('/study')
    await user.click(await screen.findByRole('button', { name: 'စာမေးပွဲ ဖြေရန်' }))
    await screen.findByRole('heading', { name: 'မေးခွန်း 1 / 1' })
    await user.keyboard('{Alt>}{Shift>}2{/Shift}{/Alt}')
    await waitFor(() =>
      expect(server.callsTo('POST /api/library/quiz/q1/answer')[0]?.body).toEqual({ index: 1 }),
    )
    expect(await screen.findByTestId('quiz-feedback')).toHaveTextContent('မှန်ပါတယ်')
  })
  it('resumes an unfinished quiz for a signed-in student and saves the final score', async () => {
    const user = userEvent.setup()
    const QUESTION_2 = { ...QUESTION, id: 'q2', question: 'Second question?' }
    const server = studyServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'GET /api/progress': {
        status: 200,
        body: {
          saving: true,
          books: [
            {
              book_id: 'b-en',
              book_title: EN_BOOK.title,
              subject: 'biology',
              language: 'en',
              chapter: null,
              last_activity: 'quiz',
              summary_part_index: 0,
              summary_total_parts: 0,
              summary_completed: false,
              quiz_best_score: null,
              quiz_last_score: null,
              quiz_total: null,
              quiz_attempt_count: 0,
              active_attempt_id: 'att-1',
              active_attempt_index: 1,
              active_attempt_score: 1,
              active_attempt_total: 2,
              updated_at: '2026-12-01T10:00:00Z',
            },
          ],
          quiz_attempts: [],
        },
      },
      'GET /api/progress/quiz/att-1/resume': {
        status: 200,
        body: {
          attempt: {
            id: 'att-1',
            book_id: 'b-en',
            book_title: EN_BOOK.title,
            subject: 'biology',
            language: 'en',
            chapter: null,
            current_index: 1,
            score: 1,
            total: 2,
            started_at: '2026-12-01T10:00:00Z',
            finished_at: null,
            updated_at: '2026-12-01T10:00:00Z',
          },
          questions: [QUESTION, QUESTION_2],
        },
      },
      'POST /api/library/quiz/q2/answer': {
        status: 200,
        body: {
          understood: true,
          chosen_index: 1,
          correct: true,
          correct_index: 1,
          correct_option: 'Thymine',
          explanation: 'Correct!',
          page: 23,
          last_page: 23,
        },
      },
      'POST /api/progress/quiz/att-1/update': {
        status: 200,
        body: {
          attempt: {
            id: 'att-1',
            book_id: 'b-en',
            book_title: EN_BOOK.title,
            subject: 'biology',
            language: 'en',
            chapter: null,
            current_index: 2,
            score: 2,
            total: 2,
            started_at: '2026-12-01T10:00:00Z',
            finished_at: '2026-12-01T10:01:00Z',
            updated_at: '2026-12-01T10:01:00Z',
          },
          progress: null,
        },
      },
    })
    renderAt('/study')
    const resumeBtn = await screen.findByRole('button', { name: 'စာမေးပွဲ ဆက်ဖြေရန်' })
    await user.click(resumeBtn)

    expect(await screen.findByRole('heading', { name: 'မေးခွန်း 2 / 2' })).toBeInTheDocument()
    expect(screen.getByText('Second question?')).toBeInTheDocument()
    await user.keyboard('b')

    await waitFor(() =>
      expect(server.callsTo('POST /api/progress/quiz/att-1/update')[0]?.body).toEqual({
        current_index: 2,
        score: 2,
        finished: true,
      }),
    )
    await user.click(screen.getByRole('button', { name: 'ရလဒ် ကြည့်ရန်' }))
    expect(await screen.findByRole('heading', { name: '2 ခုအနက် 2 ခု မှန်ပါသည်' })).toBeInTheDocument()
  })

  it('bookmarks summary part position for guests and resumes at that part', async () => {
    const user = userEvent.setup()
    studyServer({
      'GET /api/library/books/b-en/summary': {
        status: 200,
        body: {
          book_id: 'b-en',
          title: EN_BOOK.title,
          language: 'en',
          parts: [
            {
              id: 'p1',
              chapter: 'Ch 1',
              first_page: 1,
              last_page: 2,
              summary: 'First summary part.',
              segments: ['First summary part.'],
            },
            {
              id: 'p2',
              chapter: 'Ch 2',
              first_page: 3,
              last_page: 4,
              summary: 'Second summary part.',
              segments: ['Second summary part.'],
            },
          ],
        },
      },
    })
    window.sessionStorage.clear()
    renderAt('/study')
    await user.click(await screen.findByRole('button', { name: 'အနှစ်ချုပ် နားထောင်ရန်' }))
    await user.click(await screen.findByRole('button', { name: /အပိုင်း 2 မှစ၍/ }))
    await user.click(screen.getByRole('button', { name: 'စာအုပ်ရွေးရန် ပြန်သွားရန်' }))

    const continueBtn = await screen.findByRole('button', { name: 'အနှစ်ချုပ် ဆက်နားထောင်ရန်' })
    await user.click(continueBtn)
    await waitFor(() => expect(document.getElementById('summary-part-1')).toHaveFocus())
  })
})

describe('Study page: letter keys', () => {
  function server(language: 'my' | 'en', chosen: number) {
    return studyServer({
      'GET /api/library/books/b-en/quiz': {
        status: 200,
        body: { book_id: 'b-en', title: EN_BOOK.title, language, questions: [QUESTION] },
      },
      'POST /api/library/quiz/q1/answer': {
        status: 200,
        body: {
          understood: true,
          chosen_index: chosen,
          correct: chosen === 1,
          correct_index: 1,
          correct_option: 'Thymine',
          explanation: 'Adenine pairs with thymine.',
          page: 23,
          last_page: 23,
        },
      },
    })
  }

  it('pressing B chooses the second answer', async () => {
    const user = userEvent.setup()
    const api = server('en', 1)
    renderAt('/study')
    await user.click(await screen.findByRole('button', { name: 'စာမေးပွဲ ဖြေရန်' }))
    await screen.findByRole('heading', { name: 'မေးခွန်း 1 / 1' })
    await user.keyboard('b')
    await waitFor(() =>
      expect(api.callsTo('POST /api/library/quiz/q1/answer')[0]?.body).toEqual({ index: 1 }),
    )
  })

  it('in a Burmese quiz, D chooses ဃ (the fourth answer)', async () => {
    const user = userEvent.setup()
    const api = server('my', 3)
    renderAt('/study')
    await user.click(await screen.findByRole('button', { name: 'စာမေးပွဲ ဖြေရန်' }))
    await screen.findByRole('heading', { name: 'မေးခွန်း 1 / 1' })
    expect(screen.getByRole('button', { name: /ဃ. Uracil/ })).toBeInTheDocument()
    await user.keyboard('d')
    await waitFor(() =>
      expect(api.callsTo('POST /api/library/quiz/q1/answer')[0]?.body).toEqual({ index: 3 }),
    )
  })

  it('after answering, letter keys do nothing until the next question', async () => {
    const user = userEvent.setup()
    const api = server('en', 1)
    renderAt('/study')
    await user.click(await screen.findByRole('button', { name: 'စာမေးပွဲ ဖြေရန်' }))
    await screen.findByRole('heading', { name: 'မေးခွန်း 1 / 1' })
    await user.keyboard('b')
    await screen.findByTestId('quiz-feedback')
    await user.keyboard('a')
    expect(api.callsTo('POST /api/library/quiz/q1/answer')).toHaveLength(1)
  })
})

describe('Library page (helpers)', () => {
  const HELPER = { ...STUDENT, user: { ...STUDENT.user, role: 'admin' } }

  it('is only in the menu for helpers', async () => {
    installFakeServer({
      'GET /api/students/me': ME_SIGNED_IN,
      'GET /api/library/books': { status: 200, body: { books: [], can_manage: false } },
    })
    renderAt('/')
    await screen.findByRole('link', { name: 'စကားဝိုင်း မှတ်တမ်း' }).catch(() => undefined)
    expect(screen.queryByRole('link', { name: 'စာအုပ်တိုက်' })).toBeNull()
    expect(screen.getByRole('link', { name: 'အနှစ်ချုပ်နှင့် စာမေးပွဲ' })).toBeInTheDocument()
  })

  it('a helper uploads a book; errors move focus to the message', async () => {
    const user = userEvent.setup()
    const server = installFakeServer({
      'GET /api/students/me': { status: 200, body: HELPER },
      'GET /api/library/books': { status: 200, body: { books: [], can_manage: true } },
      'POST /api/library/books': error(409, 'already_added'),
    })
    renderAt('/library')
    expect(await screen.findByRole('link', { name: 'စာအုပ်တိုက်' })).toBeInTheDocument()
    const submit = await screen.findByRole('button', { name: 'စာအုပ် ထည့်ရန်' })

    await user.click(submit)
    await waitFor(() => expect(screen.getByText('ဖိုင် ရွေးပါ။')).toHaveFocus())

    const file = new File(['# Chapter 1\nText.'], 'bio.md', { type: 'text/markdown' })
    await user.upload(screen.getByLabelText('ဖိုင်'), file)
    await user.selectOptions(screen.getByLabelText('ဘာသာရပ် ရွေးရန်'), 'biology')
    await user.type(screen.getByRole('textbox', { name: /စာအုပ်အမည်/ }), 'Biology')
    await user.click(submit)
    await waitFor(() => expect(screen.getByText('ဤဖိုင်ကို ထည့်ပြီးသား ဖြစ်ပါသည်။')).toHaveFocus())
    const upload = server.callsTo('POST /api/library/books')[0]
    expect(upload.url).toContain('title=Biology')
    expect(upload.url).toContain('subject=biology')
  })
})
