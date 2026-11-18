import { useEffect, useRef, useState } from 'react'

import { subscribeToAnnouncements, type Politeness } from './announcements'

/** Delay between clearing and setting a region, so a repeated identical message is re-read. */
export const ANNOUNCE_DELAY_MS = 100

/**
 * Visually hidden live regions. Render exactly once, near the root, and keep it
 * mounted: screen readers only watch regions that exist before the text changes.
 */
export function LiveAnnouncer() {
  const [messages, setMessages] = useState<Record<Politeness, string>>({
    polite: '',
    assertive: '',
  })
  const timers = useRef<Partial<Record<Politeness, number>>>({})

  useEffect(() => {
    const pending = timers.current
    const unsubscribe = subscribeToAnnouncements((message, politeness) => {
      window.clearTimeout(pending[politeness])
      setMessages((prev) => ({ ...prev, [politeness]: '' }))
      pending[politeness] = window.setTimeout(() => {
        setMessages((prev) => ({ ...prev, [politeness]: message }))
      }, ANNOUNCE_DELAY_MS)
    })
    return () => {
      unsubscribe()
      Object.values(pending).forEach((id) => window.clearTimeout(id))
    }
  }, [])

  return (
    <>
      {/* oxlint-disable-next-line jsx-a11y/prefer-tag-over-role -- div[role=status] is announced more reliably than <output> across NVDA/TalkBack */}
      <div role="status" aria-live="polite" aria-atomic="true" className="sr-only">
        {messages.polite}
      </div>
      <div role="alert" aria-live="assertive" aria-atomic="true" className="sr-only">
        {messages.assertive}
      </div>
    </>
  )
}
