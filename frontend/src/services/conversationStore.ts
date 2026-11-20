/**
 * Browser-side conversation storage (decided with the user: nothing is stored on the server).
 *
 * sessionStorage keeps the conversation across a page reload, so a dropped connection can
 * be resumed, but forgets it when the tab closes (safer on shared computers).
 */

export interface ConversationMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  /** Assistant only: the answer was cut short at the length limit. */
  truncated?: boolean
  /** Assistant only: textbook passages were used (Phase 6). */
  grounded?: boolean
  /** Assistant only: which textbook pages (the spoken answer already names them). */
  sources?: { textbook: string; chapter: string | null; page: number | null }[]
}

export interface StoredConversation {
  id: string
  messages: ConversationMessage[]
}

export const STORAGE_KEY = 'myetsi.conversation.v1'
/** Turns sent to restore a conversation after reconnecting (the backend caps it at 20). */
export const HISTORY_MESSAGES_SENT = 20

export function newId(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function isMessage(value: unknown): value is ConversationMessage {
  const m = value as ConversationMessage
  return (
    typeof m?.id === 'string' &&
    (m.role === 'user' || m.role === 'assistant') &&
    typeof m.content === 'string'
  )
}

export function loadConversation(): StoredConversation {
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY)
    if (raw) {
      const data = JSON.parse(raw) as Partial<StoredConversation>
      if (typeof data.id === 'string' && Array.isArray(data.messages)) {
        return { id: data.id, messages: data.messages.filter(isMessage) }
      }
    }
  } catch {
    // Storage blocked or corrupt: start fresh.
  }
  return { id: newId(), messages: [] }
}

export function saveConversation(conversation: StoredConversation): void {
  try {
    if (conversation.messages.length === 0) window.sessionStorage.removeItem(STORAGE_KEY)
    else window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(conversation))
  } catch {
    // Storage full or blocked: the conversation still works for this page view.
  }
}

export function historyForServer(messages: ConversationMessage[]) {
  return messages.slice(-HISTORY_MESSAGES_SENT).map(({ role, content }) => ({ role, content }))
}
