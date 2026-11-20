import { forwardRef, type InputHTMLAttributes } from 'react'

import { inputClass } from './styles'

interface Props extends InputHTMLAttributes<HTMLInputElement> {
  id: string
  label: string
  hint?: string
  /** Shown under the label and read with the field (aria-describedby), marks it invalid. */
  error?: string | null
}

/**
 * A labelled text input. The error comes before the hint in aria-describedby, so a screen
 * reader says what is wrong first when focus moves back to the field.
 */
export const TextField = forwardRef<HTMLInputElement, Props>(function TextField(
  { id, label, hint, error, className, ...input },
  ref,
) {
  const hintId = hint ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined
  const describedBy = [errorId, hintId].filter(Boolean).join(' ') || undefined
  return (
    <div className={className}>
      <label htmlFor={id} className="block text-lg font-bold">
        {label}
      </label>
      {hint && (
        <p id={hintId} className="text-base">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className="mt-1 text-base font-bold text-red-800">
          {error}
        </p>
      )}
      <input
        id={id}
        ref={ref}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={inputClass}
        {...input}
      />
    </div>
  )
})

/** "Show password" switch for password fields (typing blind is error-prone). */
export function ShowPassword({
  id,
  checked,
  onChange,
  label,
}: {
  id: string
  checked: boolean
  onChange: (checked: boolean) => void
  label: string
}) {
  return (
    <div className="flex items-center gap-3">
      <input
        id={id}
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="h-6 w-6 shrink-0"
      />
      <label htmlFor={id} className="text-lg">
        {label}
      </label>
    </div>
  )
}
