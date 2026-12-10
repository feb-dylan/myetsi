import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '../../App'
import { STORAGE_KEY } from '../../services/conversationStore'
import { dispatchAppCommand, type VoicePromptDetail } from '../../services/voiceCommands'
import { installFakeServer, ME_GUEST } from '../../test/fakeServer'
import { FakeWebSocket, READY } from '../../test/fakeWebSocket'
import { installMediaMocks, uninstallMediaMocks } from '../../test/mediaMocks'
import { SPEAK_STORAGE_KEY, SUBJECT_STORAGE_KEY } from './LearningPage'

vi.mock('../../accessibility/earcons', () => ({ playEarcon: vi.fn(() => Promise.resolve()) }))

const L = {
  subject: 'ဘာသာရပ် ရွေးရန်',
  question: 'မေးခွန်း',
  ask: 'မေးရန်',
  newConversation: 'စကားဝိုင်း အသစ် စတင်ရန်',
  conversation: 'စကားဝိုင်း',
  speak: 'အဖြေကို အသံဖြင့် ဖွင့်ပေးရန် (MyanmarTTS)',
  record: 'အသံဖမ်းရန်',
  stop: 'အသံဖမ်းခြင်း ရပ်ရန်',
}

function renderLearning() {
  return render(
    <MemoryRouter initialEntries={['/learn']}>
      <App />
    </MemoryRouter>,
  )
}

/** Render, open the socket and answer `start` with `ready`. Returns the server side. */
function connect(ready: object = READY) {
  const view = renderLearning()
  const ws = FakeWebSocket.last()
  act(() => ws.open())
  act(() => ws.receive(ready))
  return { ws, view }
}

function answer(ws: FakeWebSocket, turn: number, text: string, segments = 0, extra = {}) {
  act(() => {
    ws.receive({ type: 'status', turn, stage: 'thinking' })
    ws.receive({
      type: 'answer',
      turn,
      answer: text,
      truncated: false,
      grounded: false,
      segments,
      ...extra,
    })
    if (segments === 0) ws.receive({ type: 'done', turn })
  })
}

const tutorStatus = () => screen.getByTestId('tutor-status')
const questionBox = () => screen.getByRole('textbox', { name: L.question })
const polite = () => screen.getByRole('status')
const alert = () => screen.getByRole('alert')

beforeEach(() => {
  window.sessionStorage.clear()
  window.localStorage.clear()
  FakeWebSocket.instances = []
  vi.stubGlobal('WebSocket', FakeWebSocket)
})

afterEach(() => {
  uninstallMediaMocks()
})

describe('Learning page: session connection', () => {
  it('connects and sends start with grade, subject, speak and history', () => {
    const { ws } = connect()
    expect(ws.url).toMatch(/\/ws\/learning-session$/)
    expect(ws.messages()[0]).toEqual({
      type: 'start',
      grade: 12,
      subject: 'myanmar',
      speak: true,
      language: 'my',
      mode: 'book',
      history: [],
    })
    expect(tutorStatus()).toHaveTextContent('မေးခွန်းကို အသံဖြင့် ဖြစ်စေ')
  })

  it('shows "connecting" until the server is ready', () => {
    renderLearning()
    expect(tutorStatus()).toHaveTextContent('ဆာဗာနှင့် ချိတ်ဆက်နေပါသည်')
  })

  it('announces a lost connection, offers to reconnect, and restores the conversation', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'ပထမ{Enter}')
    answer(ws, 1, 'ပထမ အဖြေ')

    act(() => ws.drop())
    await waitFor(() => expect(alert()).toHaveTextContent('ချိတ်ဆက်မှု ပြတ်သွားပါသည်'))
    await user.click(screen.getByRole('button', { name: 'ယခု ပြန်ချိတ်ရန်' }))

    const ws2 = FakeWebSocket.last()
    expect(ws2).not.toBe(ws)
    act(() => ws2.open())
    expect(ws2.messages()[0].history).toEqual([
      { role: 'user', content: 'ပထမ' },
      { role: 'assistant', content: 'ပထမ အဖြေ' },
    ])
    act(() => ws2.receive(READY))
    await waitFor(() => expect(polite()).toHaveTextContent('ပြန်လည် ချိတ်ဆက်မိပါပြီ'))
    expect(screen.queryByRole('button', { name: 'ယခု ပြန်ချိတ်ရန်' })).not.toBeInTheDocument()
  })

  it('a question cut off by a dropped connection reports a network error', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'မေး{Enter}')
    act(() => ws.drop())
    await waitFor(() => expect(alert()).toHaveTextContent('သင့်မေးခွန်းကို မဖြေနိုင်ခဲ့ပါ'))
    expect(questionBox()).toHaveValue('မေး') // kept, so it can be sent again
  })

  it('asking before the connection is ready gives a clear message', async () => {
    const user = userEvent.setup()
    renderLearning()
    await user.type(questionBox(), 'မေး{Enter}')
    await waitFor(() => expect(alert()).toHaveTextContent('ဆာဗာနှင့် ချိတ်ဆက်၍ မရပါ'))
  })

  it('says when spoken answers are unavailable', () => {
    connect({ ...READY, tts: false })
    expect(screen.getByText(/အသံဖြင့် ဖွင့်ပေးသည့်စနစ် လောလောဆယ် မရနိုင်ပါ/)).toBeInTheDocument()
  })
})

describe('Learning page: typed questions', () => {
  it('has labelled sections, Grade 12 and a subject select with six subjects', () => {
    connect()
    expect(screen.getByRole('region', { name: 'ဘာသာရပ်' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'စာဖြင့် မေးရန်' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: L.conversation })).toBeInTheDocument()
    expect(screen.getByText('အတန်း 12')).toBeInTheDocument()
    const select = screen.getByRole('combobox', { name: L.subject })
    expect(within(select).getAllByRole('option')).toHaveLength(6)
    expect(screen.getByText('မေးခွန်း မမေးရသေးပါ။')).toBeInTheDocument()
  })

  it('remembers the subject and tells the server', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.selectOptions(screen.getByRole('combobox', { name: L.subject }), 'physics')
    expect(ws.lastMessage()).toEqual({ type: 'set_subject', subject: 'physics' })
    expect(window.localStorage.getItem(SUBJECT_STORAGE_KEY)).toBe('physics')
  })

  it('asks with Enter; a text-only answer is read out in full', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'H2O ဆိုတာ ဘာလဲ{Enter}')
    expect(ws.lastMessage()).toEqual({ type: 'ask_text', question: 'H2O ဆိုတာ ဘာလဲ', turn: 1 })

    act(() => ws.receive({ type: 'status', turn: 1, stage: 'thinking' }))
    expect(tutorStatus()).toHaveTextContent('AI ဆရာ စဉ်းစားနေပါသည်')
    expect(tutorStatus()).toHaveAttribute('aria-busy', 'true')

    answer(ws, 1, 'ရေသည် အရည် ဖြစ်ပါတယ်။')
    const items = within(screen.getByTestId('conversation')).getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('H2O ဆိုတာ ဘာလဲ')
    expect(items[1]).toHaveTextContent('ရေသည် အရည် ဖြစ်ပါတယ်။')
    expect(items[1]).toHaveTextContent('ဖတ်စာအုပ်နှင့် တိုက်စစ်ထားခြင်း မရှိပါ')
    await waitFor(() => expect(polite()).toHaveTextContent('AI ဆရာ၏ အဖြေ- ရေသည် အရည်'))
    await waitFor(() => expect(questionBox()).toHaveValue(''))
    expect(tutorStatus()).toHaveAttribute('aria-busy', 'false')
  })

  it('follow-ups use increasing turn numbers; stale turns are ignored', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'ပထမ{Enter}')
    // Asking again before the answer interrupts the first question.
    await user.type(questionBox(), '{Control>}a{/Control}ဒုတိယ{Enter}')
    expect(ws.lastMessage()).toMatchObject({ type: 'ask_text', question: 'ဒုတိယ', turn: 2 })

    answer(ws, 1, 'ဟောင်းသော အဖြေ') // late reply for the abandoned turn
    expect(screen.queryByText('ဟောင်းသော အဖြေ')).not.toBeInTheDocument()
    answer(ws, 2, 'အသစ် အဖြေ')
    expect(screen.getByText('အသစ် အဖြေ')).toBeInTheDocument()
  })

  it.each([
    ['llm_rate_limited', { retry_after: 20 }, 'AI ဆရာ အလုပ်များနေပါသည်။ 20 စက္ကန့်'],
    ['rate_limited', {}, 'မေးခွန်းများ မြန်မြန် မေးနေပါသည်'],
    ['llm_unavailable', {}, 'AI ဆရာ လောလောဆယ် အသုံးမပြုနိုင်ပါ'],
    ['llm_timeout', {}, 'ဖြေကြားချိန် ကြာလွန်းပါသည်'],
    ['no_speech', {}, 'စကားသံ မကြားရပါ'],
    ['something_new', {}, 'AI ဆရာထံမှ အဖြေ မရပါ'],
  ])('announces %s in Burmese and keeps the question', async (code, extra, text) => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'ရေ ဆိုတာ ဘာလဲ{Enter}')
    act(() => ws.receive({ type: 'error', turn: 1, code, ...extra }))
    await waitFor(() => expect(alert()).toHaveTextContent(text))
    expect(questionBox()).toHaveValue('ရေ ဆိုတာ ဘာလဲ')
  })

  it('an empty question is an error without contacting the server', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.click(screen.getByRole('button', { name: L.ask }))
    await waitFor(() => expect(alert()).toHaveTextContent('မေးခွန်း ရိုက်ထည့်ပါ'))
    expect(ws.messages()).toHaveLength(1) // only `start`
  })

  it('Escape cancels a pending question', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'မေး{Enter}')
    await user.keyboard('{Escape}')
    expect(ws.lastMessage()).toEqual({ type: 'cancel' })
    await waitFor(() => expect(polite()).toHaveTextContent('မေးခွန်းကို ရပ်လိုက်ပါပြီ'))
  })

  it('Alt+Shift+L moves focus to the latest answer', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.keyboard('{Alt>}{Shift>}L{/Shift}{/Alt}')
    await waitFor(() => expect(polite()).toHaveTextContent('အဖြေ မရှိသေးပါ'))
    await user.type(questionBox(), 'မေး{Enter}')
    answer(ws, 1, 'နောက်ဆုံး အဖြေ')
    await user.keyboard('{Alt>}{Shift>}L{/Shift}{/Alt}')
    expect(document.activeElement).toHaveTextContent('နောက်ဆုံး အဖြေ')
  })

  it('new conversation resets here and on the server', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'မေး{Enter}')
    answer(ws, 1, 'အဖြေ')
    expect(window.sessionStorage.getItem(STORAGE_KEY)).toContain('မေး')

    const button = screen.getByRole('button', { name: L.newConversation })
    await user.click(button)
    expect(ws.lastMessage()).toEqual({ type: 'reset' })
    expect(screen.queryByTestId('conversation')).not.toBeInTheDocument()
    expect(button).toHaveFocus()
    expect(tutorStatus()).toHaveTextContent('စကားဝိုင်း အသစ် စတင်ပါပြီ')
    // The assistant then introduces the new conversation and asks what to study.
    await waitFor(() => expect(polite()).toHaveTextContent('ဉာဏ်ရည်တု လက်ထောက်'))
    expect(window.sessionStorage.getItem(STORAGE_KEY)).toBeNull()
  })

  it('restores the conversation after a page reload', async () => {
    const user = userEvent.setup()
    const { ws, view } = connect()
    await user.type(questionBox(), 'မေး{Enter}')
    answer(ws, 1, 'သိမ်းထားသော အဖြေ')
    view.unmount()

    const again = connect()
    expect(screen.getByText('သိမ်းထားသော အဖြေ')).toBeInTheDocument()
    expect(again.ws.messages()[0].history).toHaveLength(2)
  })

  it('the speak setting is remembered and sent to the server', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    const box = screen.getByRole('checkbox', { name: L.speak })
    expect(box).toBeChecked()
    await user.click(box)
    expect(ws.lastMessage()).toEqual({ type: 'set_speak', speak: false })
    expect(window.localStorage.getItem(SPEAK_STORAGE_KEY)).toBe('false')
  })
})

describe('Learning page: English subject', () => {
  const tipButton = 'အင်္ဂလိပ်စာ အဖြေများကို screen reader ဖြင့် ဖတ်ရန်'

  it('choosing English with spoken answers on announces the screen reader tip', async () => {
    const user = userEvent.setup()
    connect()
    expect(screen.queryByTestId('english-tip')).not.toBeInTheDocument()
    await user.selectOptions(screen.getByRole('combobox', { name: L.subject }), 'english')
    expect(screen.getByTestId('english-tip')).toHaveTextContent(/အင်္ဂလိပ် စကားလုံးများကို မဖတ်နိုင်/)
    await waitFor(() => expect(polite()).toHaveTextContent(/အင်္ဂလိပ် စကားလုံးများကို မဖတ်နိုင်/))
  })

  it('the tip button turns spoken answers off and keeps focus on the setting', async () => {
    const user = userEvent.setup()
    window.localStorage.setItem(SUBJECT_STORAGE_KEY, 'english')
    const { ws } = connect()
    await user.click(screen.getByRole('button', { name: tipButton }))
    const box = screen.getByRole('checkbox', { name: L.speak })
    expect(box).not.toBeChecked()
    expect(box).toHaveFocus()
    expect(ws.lastMessage()).toEqual({ type: 'set_speak', speak: false })
    expect(window.localStorage.getItem(SPEAK_STORAGE_KEY)).toBe('false')
    expect(screen.queryByTestId('english-tip')).not.toBeInTheDocument()
    await waitFor(() => expect(polite()).toHaveTextContent('အသံဖြင့် ဖွင့်ခြင်း ပိတ်ထားပါပြီ'))
  })

  it('no tip when spoken answers are off or unavailable', () => {
    window.localStorage.setItem(SUBJECT_STORAGE_KEY, 'english')
    connect({ ...READY, tts: false })
    expect(screen.queryByTestId('english-tip')).not.toBeInTheDocument()
  })
})

describe('Learning page: spoken answers', () => {
  const wav = () => new Blob([new Uint8Array([82, 73, 70, 70])], { type: 'audio/wav' })

  function speakAnswer(ws: FakeWebSocket, turn: number, segments: number) {
    answer(ws, turn, 'ပထမ စာကြောင်း။ ဒုတိယ စာကြောင်း။', segments)
    act(() => ws.receive({ type: 'status', turn, stage: 'speaking' }))
  }

  function sendSegment(ws: FakeWebSocket, turn: number, index: number, total: number) {
    act(() => {
      ws.receive({ type: 'audio', turn, index, total, duration: 1.2 })
      ws.receiveBinary(wav())
    })
  }

  it('plays segments in order as they arrive and announces briefly', async () => {
    installMediaMocks()
    const play = vi.mocked(HTMLMediaElement.prototype.play)
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'မေး{Enter}')
    speakAnswer(ws, 1, 2)

    // Short notice instead of reading the whole text over the voice.
    await waitFor(() => expect(polite()).toHaveTextContent('အသံဖြင့် ဖွင့်ပေးနေပါသည်'))
    expect(polite()).not.toHaveTextContent('ပထမ စာကြောင်း')
    expect(screen.getByTestId('answer-audio-state')).toHaveTextContent('အသံ ပြင်ဆင်နေပါသည်')

    play.mockClear()
    sendSegment(ws, 1, 0, 2)
    expect(play).toHaveBeenCalledTimes(1)
    expect(screen.getByTestId('answer-audio-state')).toHaveTextContent('ဖွင့်နေပါသည်')
  })

  it('Pause/Resume is one button; Stop and Repeat work; Alt+Shift+P toggles', async () => {
    installMediaMocks()
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'မေး{Enter}')
    speakAnswer(ws, 1, 1)
    sendSegment(ws, 1, 0, 1)
    act(() => ws.receive({ type: 'done', turn: 1 }))

    const toggle = screen.getByRole('button', { name: 'ခဏရပ်ရန်' })
    expect(toggle).toHaveAttribute('aria-keyshortcuts', 'Alt+Shift+P')
    await user.click(toggle)
    expect(toggle).toHaveTextContent('ဆက်ဖွင့်ရန်')
    await waitFor(() => expect(polite()).toHaveTextContent('ခဏရပ်ထားပါသည်'))
    expect(toggle).toHaveFocus()

    await user.keyboard('{Alt>}{Shift>}P{/Shift}{/Alt}')
    expect(toggle).toHaveTextContent('ခဏရပ်ရန်')

    await user.click(screen.getByRole('button', { name: 'ရပ်ရန်' }))
    await waitFor(() => expect(polite()).toHaveTextContent('ရပ်လိုက်ပါပြီ'))
    expect(toggle).toHaveTextContent('ထပ်ဖွင့်ရန်')

    await user.click(screen.getByRole('button', { name: 'အစမှ ပြန်ဖွင့်ရန်' }))
    expect(screen.getByTestId('answer-audio-state')).toHaveTextContent('ဖွင့်နေပါသည်')
  })

  it('an audio failure keeps the text and says where to find it', async () => {
    installMediaMocks()
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'မေး{Enter}')
    speakAnswer(ws, 1, 2)
    act(() => ws.receive({ type: 'audio_error', turn: 1, index: 0, code: 'synthesis_failed' }))
    await waitFor(() => expect(alert()).toHaveTextContent('အသံဖြင့် ဆက်ဖွင့်၍ မရပါ'))
    expect(screen.getByText('ပထမ စာကြောင်း။ ဒုတိယ စာကြောင်း။')).toBeInTheDocument()
  })
})

describe('Learning page: voice questions (hands-free)', () => {
  it('stopping the recording sends it at once and the transcript is announced', async () => {
    installMediaMocks()
    const user = userEvent.setup()
    const { ws } = connect()

    await user.click(screen.getByRole('button', { name: L.record }))
    await screen.findByRole('button', { name: L.stop })
    await user.click(screen.getByRole('button', { name: L.stop }))

    await waitFor(() => expect(ws.lastMessage()).toMatchObject({ type: 'ask_audio', turn: 1 }))
    expect(ws.sent.at(-1)).toBeInstanceOf(Blob)
    // No review step in hands-free mode.
    expect(screen.queryByRole('button', { name: 'ပို့ရန်' })).not.toBeInTheDocument()

    act(() => {
      ws.receive({ type: 'status', turn: 1, stage: 'transcribing' })
    })
    await waitFor(() => expect(polite()).toHaveTextContent('စာသားအဖြစ် ပြောင်းနေပါသည်'))
    act(() => ws.receive({ type: 'transcript', turn: 1, text: 'ဓာတ်ပုံဆိုတာဘာလဲ' }))
    await waitFor(() =>
      expect(polite()).toHaveTextContent('သင်ပြောခဲ့သည်မှာ- ဓာတ်ပုံဆိုတာဘာလဲ။ AI ဆရာကို မေးနေပါသည်'),
    )
    answer(ws, 1, 'ဓာတ်ပုံ အဖြေ')
    const items = within(screen.getByTestId('conversation')).getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('ဓာတ်ပုံဆိုတာဘာလဲ')
  })

  it('starting a new recording interrupts the pending question', async () => {
    installMediaMocks()
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'မေး{Enter}')
    await user.click(screen.getByRole('button', { name: L.record }))
    expect(ws.messages().map((m) => m.type)).toContain('cancel')
  })
})

describe('Learning page: shortcuts help', () => {
  it('lists the answer and latest-answer shortcuts', () => {
    connect()
    const help = screen.getByRole('region', { name: 'ကီးဘုတ် ဖြတ်လမ်းများ' })
    expect(within(help).getByText('နောက်ဆုံး အဖြေသို့ သွားရန်')).toBeInTheDocument()
    expect(within(help).getByText('အဖြေကို ခဏရပ်ရန် သို့မဟုတ် ဆက်ဖွင့်ရန်')).toBeInTheDocument()
  })
})

describe('Learning page: textbook answers', () => {
  it('a grounded answer says it comes from the textbook (no "not checked" note)', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.type(questionBox(), 'မေး{Enter}')
    answer(ws, 1, 'ဖတ်စာအုပ်မှ အဖြေ', 0, {
      grounded: true,
      sources: [{ textbook: 'ဇီဝဗေဒ', chapter: 'အခန်း ၂', page: 3 }],
    })
    const item = within(screen.getByTestId('conversation')).getAllByRole('listitem')[1]
    expect(item).toHaveTextContent('ဤအဖြေကို ဖတ်စာအုပ်မှ ယူထားပါသည်')
    expect(item).not.toHaveTextContent('တိုက်စစ်ထားခြင်း မရှိပါ')
    expect(window.sessionStorage.getItem(STORAGE_KEY)).toContain('အခန်း ၂')
  })
})

describe('Learning page: language and mode switches', () => {
  const english = () => screen.getByRole('radio', { name: 'English' })
  const burmese = () => screen.getByRole('radio', { name: 'မြန်မာ' })
  const freeMode = () => screen.getByRole('radio', { name: 'အထွေထွေ ဗဟုသုတ (ဘာမဆို မေးနိုင်)' })

  it('starts in Burmese and book mode, both as labelled radio groups', () => {
    connect()
    expect(screen.getByRole('group', { name: 'မေးခွန်းနှင့် အဖြေ ဘာသာစကား' })).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'အဖြေ ရယူရာနေရာ' })).toBeInTheDocument()
    expect(burmese()).toBeChecked()
    expect(screen.getByRole('radio', { name: 'မြန်မာစာ ဖတ်စာအုပ်မှ' })).toBeChecked()
  })

  it('switching to English tells the server, announces it and is remembered', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.click(english())
    expect(ws.messages()).toContainEqual({ type: 'set_language', language: 'en' })
    await waitFor(() => expect(polite()).toHaveTextContent('အင်္ဂလိပ်ဘာသာဖြင့် မေးဖြေပါမည်'))
    expect(window.localStorage.getItem('myetsi.answerLanguage')).toBe('en')
  })

  it('switching to free mode tells the server and labels answers as general knowledge', async () => {
    const user = userEvent.setup()
    const { ws } = connect()
    await user.click(freeMode())
    expect(ws.messages()).toContainEqual({ type: 'set_mode', mode: 'free' })
    await user.type(questionBox(), 'What is a rainbow?{Enter}')
    answer(ws, 1, 'A rainbow is light split by raindrops.', 0, { language: 'en', mode: 'free' })
    const item = screen.getByText('A rainbow is light split by raindrops.')
    expect(item).toHaveAttribute('lang', 'en')
    expect(screen.getByText('အထွေထွေ ဗဟုသုတ အဖြေ ဖြစ်ပြီး ဖတ်စာအုပ်မှ မဟုတ်ပါ။')).toBeInTheDocument()
    expect(screen.queryByText('ဤအဖြေကို ဖတ်စာအုပ်နှင့် တိုက်စစ်ထားခြင်း မရှိပါ။')).toBeNull()
  })

  it('a saved choice is sent in start after a reload', () => {
    window.localStorage.setItem('myetsi.answerLanguage', 'en')
    window.localStorage.setItem('myetsi.studyMode', 'free')
    const { ws } = connect()
    expect(ws.messages()[0]).toMatchObject({ type: 'start', language: 'en', mode: 'free' })
    expect(english()).toBeChecked()
  })

  it('says to type when English voice questions are not available', async () => {
    const user = userEvent.setup()
    connect({ ...READY, asr_en: false })
    expect(screen.queryByTestId('english-voice-missing')).toBeNull()
    await user.click(english())
    expect(screen.getByTestId('english-voice-missing')).toBeInTheDocument()
  })
})

describe('Learning page: voice conversation setup (စကားဝိုင်း)', () => {
  it('introduces itself, asks only for the missing choice, then accepts questions', async () => {
    const prompts: VoicePromptDetail[] = []
    const onPrompt = (event: Event) => {
      const detail = (event as CustomEvent<VoicePromptDetail>).detail
      if (detail) prompts.push(detail)
    }
    window.addEventListener('myetsi:voice-prompt', onPrompt)
    try {
      installFakeServer({ 'GET /api/students/me': ME_GUEST })
      const { ws } = connect()
      // The assistant introduces itself when the new conversation opens — speaking
      // only; the microphone stays off until the student taps it.
      await waitFor(() => expect(prompts.some((p) => p.spoken?.includes('ဟေး'))).toBe(true))
      expect(prompts[0].listenAfter).toBe(false)

      // Subject only: the assistant asks for the language, nothing is applied yet.
      act(() => dispatchAppCommand({ action: 'question', target: 'I want to learn Physics' }))
      await waitFor(() => expect(prompts.some((p) => p.message.includes('အင်္ဂလိပ်'))).toBe(true))
      expect(screen.getByLabelText(L.subject)).toHaveValue('myanmar')

      // Language given: subject + language are applied and the session is ready.
      act(() => dispatchAppCommand({ action: 'question', target: 'English please' }))
      await waitFor(() => expect(screen.getByLabelText(L.subject)).toHaveValue('physics'))
      expect(screen.getByRole('radio', { name: 'English' })).toBeChecked()
      await waitFor(() => expect(prompts.some((p) => p.message.includes('ရူပဗေဒ'))).toBe(true))

      // Now spoken text goes to the tutor as a question.
      act(() => dispatchAppCommand({ action: 'question', target: 'What is gravity?' }))
      await waitFor(() =>
        expect(ws.messages()).toContainEqual(
          expect.objectContaining({ type: 'ask_text', question: 'What is gravity?' }),
        ),
      )
    } finally {
      window.removeEventListener('myetsi:voice-prompt', onPrompt)
    }
  })
})
