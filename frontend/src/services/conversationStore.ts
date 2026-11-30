/**
 * Browser-side conversation storage. Guests: nothing is stored on the server. Signed-in
 * students: the server also saves it (Phase 7) and `serverId` links the two.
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
  /** Language of the message ("en" sets lang="en" so screen readers switch voice). */
  lang?: 'my' | 'en'
  /** Assistant only: "free" answers are general knowledge, not from the textbook. */
  mode?: 'book' | 'free'
}

export interface StoredConversation {
  id: string
  messages: ConversationMessage[]
  /**
   * Signed-in students: the id of the saved conversation on the server (Phase 7), so a
   * reconnect, or "Continue" from the history page, keeps adding to the same one.
   */
  serverId?: string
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
        const conversation: StoredConversation = {
          id: data.id,
          messages: data.messages.filter(isMessage),
        }
        if (typeof data.serverId === 'string') conversation.serverId = data.serverId
        return conversation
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

/** Forget the conversation in this tab (signing out on a shared computer). */
export function clearConversation(): void {
  try {
    window.sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    // Storage blocked: nothing was stored.
  }
}

export function historyForServer(messages: ConversationMessage[]) {
  return messages.slice(-HISTORY_MESSAGES_SENT).map(({ role, content }) => ({ role, content }))
}
