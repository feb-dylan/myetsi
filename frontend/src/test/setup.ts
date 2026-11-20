import '@testing-library/jest-dom/vitest'
import '../i18n'

import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

beforeEach(() => {
  // No real network in tests. By default requests never answer, so the app stays in its
  // "checking who is signed in" state (no account links, behaves as a guest). Tests that
  // need the server stub fetch themselves (see src/test/fakeServer.ts).
  vi.stubGlobal(
    'fetch',
    vi.fn(() => new Promise<Response>(() => {})),
  )
})

afterEach(() => {
  cleanup()
})
