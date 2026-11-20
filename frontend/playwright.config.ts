/**
 * Real-browser tests (Phase 8): accessibility audits including colour contrast, reflow at
 * 400% zoom, touch-target sizes, focus visibility and keyboard-only journeys.
 *
 * The backend is faked inside the browser (e2e/fakeBackend.ts), so no AI quota is used and no
 * server needs to run. Run: `npm run test:e2e` (first time: `npx playwright install chromium`).
 */
import { defineConfig, devices } from '@playwright/test'

const PORT = 5174 // not 5173, so it never collides with your own `npm run dev`

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  fullyParallel: true,
  // Several Chromium windows at once overload a typical laptop (8 GB RAM) and cause timeouts.
  workers: process.env.CI ? 2 : 3,
  expect: { timeout: 10_000 },
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }]],
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: 'retain-on-failure',
  },
  projects: [
    {
      name: 'desktop',
      use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } },
    },
    // Android phone size and touch (Chromium engine, like Chrome on Android).
    { name: 'phone', use: { ...devices['Pixel 7'] } },
  ],
  // The production build (what students get), served by `vite preview`: fast and stable even
  // with many browsers in parallel, unlike the on-demand dev server.
  webServer: {
    command: `npm run build && npx vite preview --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
})
