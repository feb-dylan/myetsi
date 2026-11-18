/**
 * Screen-reader announcements.
 *
 * Call `announce()` from anywhere (components, hooks, plain modules). The
 * <LiveAnnouncer /> rendered once in the layout speaks the message through
 * an ARIA live region.
 *
 * - 'polite'    : status updates (recording started, processing, ...). Waits for the
 *                 screen reader to finish what it is saying.
 * - 'assertive' : errors that need attention now. Interrupts current speech.
 */
export type Politeness = 'polite' | 'assertive'

type Listener = (message: string, politeness: Politeness) => void

const listeners = new Set<Listener>()

export function announce(message: string, politeness: Politeness = 'polite'): void {
  const text = message.trim()
  if (!text) return
  listeners.forEach((listener) => listener(text, politeness))
}

export function subscribeToAnnouncements(listener: Listener): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}
