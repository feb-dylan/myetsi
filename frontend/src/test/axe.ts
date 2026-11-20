/**
 * Automatic accessibility audit with axe-core (WCAG 2.2 A/AA rules).
 *
 * jsdom has no layout, so rules that need real rendering (colour contrast, target size,
 * reflow) are checked in the Playwright browser tests (e2e/) instead.
 */
import axe from 'axe-core'
import { expect } from 'vitest'

const NEEDS_LAYOUT = ['color-contrast', 'color-contrast-enhanced', 'target-size']

export async function expectNoAxeViolations(context: Element = document.body): Promise<void> {
  const results = await axe.run(context, {
    runOnly: {
      type: 'tag',
      values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'],
    },
    rules: Object.fromEntries(NEEDS_LAYOUT.map((id) => [id, { enabled: false }])),
    resultTypes: ['violations'],
  })
  const problems = results.violations.map(
    (v) =>
      `${v.id} (${v.impact}): ${v.help}\n    ${v.nodes.map((n) => n.target.join(' ')).join('\n    ')}`,
  )
  expect(problems, problems.join('\n')).toEqual([])
}
