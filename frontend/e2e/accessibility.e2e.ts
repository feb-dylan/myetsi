/**
 * Phase 8.2 in a real browser: axe (with colour contrast and target size), reflow at 400%
 * zoom (320 CSS px), 200% zoom with WCAG text spacing, touch-target sizes, visible focus.
 */
import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

import { fakeBackend, t } from './fakeBackend'

interface PageCase {
  name: string
  path: string
  signedIn: boolean
  /** Visible once the page has loaded its data. */
  ready: (page: Page) => Promise<void>
}

const heading = (page: Page, key: string) =>
  expect(page.getByRole('heading', { level: 1, name: t(key) })).toBeVisible()

const PAGES: PageCase[] = [
  { name: 'home', path: '/', signedIn: false, ready: (p) => heading(p, 'app.name') },
  {
    name: 'learning (guest)',
    path: '/learn',
    signedIn: false,
    ready: (p) => expect(p.getByTestId('saving-note')).toBeVisible(),
  },
  {
    name: 'register',
    path: '/register',
    signedIn: false,
    ready: (p) => heading(p, 'pages.register.title'),
  },
  { name: 'login', path: '/login', signedIn: false, ready: (p) => heading(p, 'pages.login.title') },
  {
    name: 'learning (signed in)',
    path: '/learn',
    signedIn: true,
    ready: (p) => expect(p.getByTestId('saving-note')).toBeVisible(),
  },
  {
    name: 'settings',
    path: '/settings',
    signedIn: true,
    ready: (p) => expect(p.getByLabel(t('settings.defaultSubject'))).toBeVisible(),
  },
  {
    name: 'history',
    path: '/history',
    signedIn: true,
    ready: (p) => expect(p.getByRole('region', { name: t('history.sessionsTitle') })).toBeVisible(),
  },
  {
    name: 'study',
    path: '/study',
    signedIn: false,
    ready: (p) => expect(p.getByRole('radio', { name: 'ဇီဝဗေဒ ဖတ်စာအုပ်' })).toBeVisible(),
  },
  {
    name: 'saved conversation',
    path: '/history/c1',
    signedIn: true,
    ready: (p) => expect(p.getByTestId('conversation')).toBeVisible(),
  },
]

async function open(page: Page, c: PageCase) {
  await fakeBackend(page, { signedIn: c.signedIn })
  await page.goto(c.path)
  // Header settled (account links shown), then the page's own content.
  const nav = page.getByRole('navigation')
  await expect(
    c.signedIn
      ? nav.getByRole('button', { name: t('nav.signOut') })
      : nav.getByRole('link', { name: t('nav.register') }),
  ).toBeVisible()
  await c.ready(page)
}

for (const c of PAGES) {
  test.describe(c.name, () => {
    test('axe audit, including colour contrast and target size', async ({ page }) => {
      // Contrast checks on long Burmese text are slow, especially with many browsers open.
      test.slow()
      await open(page, c)
      const results = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
        .analyze()
      const problems = results.violations.map(
        (v) => `${v.id}: ${v.help} -> ${v.nodes.map((n) => n.target.join(' ')).join(' | ')}`,
      )
      expect(problems).toEqual([])
    })

    test('reflows at 400% zoom (320 px wide): no sideways scrolling', async ({ page }) => {
      await page.setViewportSize({ width: 320, height: 256 })
      await open(page, c)
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      )
      expect(overflow).toBeLessThanOrEqual(0)
    })

    test('200% zoom with increased text spacing still fits', async ({ page }) => {
      await page.setViewportSize({ width: 640, height: 400 })
      await open(page, c)
      // WCAG 1.4.12 text spacing.
      await page.addStyleTag({
        content:
          '* { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; } p { margin-bottom: 2em !important; }',
      })
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      )
      expect(overflow).toBeLessThanOrEqual(0)
    })

    test('controls are large enough to tap', async ({ page }) => {
      await open(page, c)
      const small = await page.evaluate(() => {
        const found: string[] = []
        for (const el of document.querySelectorAll<HTMLElement>(
          'a[href], button, input, select, textarea',
        )) {
          const box = el.getBoundingClientRect()
          if (box.width <= 1 || box.height <= 1) continue // visually hidden (e.g. skip link)
          const isBox = el instanceof HTMLInputElement && ['checkbox', 'radio'].includes(el.type)
          const min = isBox ? 24 : 44
          if (box.width < min || box.height < min) {
            found.push(
              `${el.tagName.toLowerCase()} "${el.textContent?.trim().slice(0, 30)}" ${Math.round(box.width)}x${Math.round(box.height)}`,
            )
          }
        }
        return found
      })
      expect(small).toEqual([])
    })

    test('keyboard focus is always visible', async ({ page, isMobile }) => {
      test.skip(isMobile, 'keyboard checks run on desktop')
      await open(page, c)
      const hidden: string[] = []
      for (let i = 0; i < 25; i++) {
        await page.keyboard.press('Tab')
        const info = await page.evaluate(() => {
          const el = document.activeElement as HTMLElement | null
          if (!el || el === document.body) return null
          const style = getComputedStyle(el)
          const visible = style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) >= 2
          return {
            visible,
            name: `${el.tagName.toLowerCase()} "${el.textContent?.trim().slice(0, 30)}"`,
          }
        })
        if (info && !info.visible) hidden.push(info.name)
      }
      expect(hidden).toEqual([])
    })
  })
}
