import { useEffect, useId, useRef, useState } from 'react'

import { announce } from '../../accessibility/announcements'
import { secondaryButton } from '../AudioPlayer/AudioPlayer'
import { dangerButton } from './styles'

interface Props {
  label: string
  question: string
  confirmLabel: string
  cancelLabel: string
  /** Announced when the student cancels. */
  cancelledMessage: string
  busyLabel: string
  /** Runs after "Yes". */
  onConfirm: () => Promise<void>
}

/**
 * A destructive action with an inline confirmation step (no browser dialog): the question
 * gets focus so the screen reader reads it, followed by "Yes, delete" and "Cancel".
 * Cancel puts focus back on the original button.
 */
export function ConfirmButton({
  label,
  question,
  confirmLabel,
  cancelLabel,
  cancelledMessage,
  busyLabel,
  onConfirm,
}: Props) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const questionId = useId()
  const questionRef = useRef<HTMLParagraphElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const returnFocus = useRef(false)

  useEffect(() => {
    if (open) questionRef.current?.focus()
    else if (returnFocus.current) {
      returnFocus.current = false
      triggerRef.current?.focus()
    }
  }, [open])

  async function confirm() {
    if (busy) return
    setBusy(true)
    try {
      await onConfirm()
    } finally {
      // Focus goes back to the button (never lost to <body>); if the action navigated
      // away, this component is gone and nothing happens.
      returnFocus.current = true
      setBusy(false)
      setOpen(false)
    }
  }

  function cancel() {
    returnFocus.current = true
    setOpen(false)
    announce(cancelledMessage)
  }

  if (!open) {
    return (
      <button ref={triggerRef} type="button" onClick={() => setOpen(true)} className={dangerButton}>
        {label}
      </button>
    )
  }
  return (
    <fieldset
      aria-labelledby={questionId}
      className="space-y-3 rounded-lg border-2 border-red-800 p-4"
    >
      <p id={questionId} ref={questionRef} tabIndex={-1} className="text-lg font-bold">
        {question}
      </p>
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={() => void confirm()}
          aria-disabled={busy}
          aria-busy={busy}
          className={dangerButton}
        >
          {busy ? busyLabel : confirmLabel}
        </button>
        <button type="button" onClick={cancel} className={secondaryButton}>
          {cancelLabel}
        </button>
      </div>
    </fieldset>
  )
}
