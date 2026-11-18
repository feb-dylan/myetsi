import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { announce } from './announcements'
import { ANNOUNCE_DELAY_MS, LiveAnnouncer } from './LiveAnnouncer'

describe('LiveAnnouncer', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  function flush() {
    act(() => {
      vi.advanceTimersByTime(ANNOUNCE_DELAY_MS)
    })
  }

  it('renders empty polite and assertive live regions', () => {
    render(<LiveAnnouncer />)
    expect(screen.getByRole('status')).toHaveAttribute('aria-live', 'polite')
    expect(screen.getByRole('status')).toBeEmptyDOMElement()
    expect(screen.getByRole('alert')).toHaveAttribute('aria-live', 'assertive')
  })

  it('announces polite messages in the status region', () => {
    render(<LiveAnnouncer />)
    act(() => announce('အသံဖမ်းနေသည်'))
    flush()
    expect(screen.getByRole('status')).toHaveTextContent('အသံဖမ်းနေသည်')
    expect(screen.getByRole('alert')).toBeEmptyDOMElement()
  })

  it('announces assertive messages in the alert region', () => {
    render(<LiveAnnouncer />)
    act(() => announce('Microphone blocked', 'assertive'))
    flush()
    expect(screen.getByRole('alert')).toHaveTextContent('Microphone blocked')
  })

  it('clears then re-sets so the same message is read again', () => {
    render(<LiveAnnouncer />)
    act(() => announce('Done'))
    flush()
    act(() => announce('Done'))
    expect(screen.getByRole('status')).toBeEmptyDOMElement()
    flush()
    expect(screen.getByRole('status')).toHaveTextContent('Done')
  })

  it('ignores blank messages', () => {
    render(<LiveAnnouncer />)
    act(() => announce('   '))
    flush()
    expect(screen.getByRole('status')).toBeEmptyDOMElement()
  })
})
