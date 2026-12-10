/**
 * Phase 8.1/8.2: the main student journeys done with the keyboard only, as a screen-reader
 * user would (Tab, Enter, Space, arrow keys; never the mouse).
 */
import { expect, test, type Locator, type Page } from '@playwright/test'

import { ANSWER, fakeBackend, t } from './fakeBackend'

test.skip(({ isMobile }) => isMobile, 'keyboard journeys run on desktop')

/** Open a page and wait until the header knows who is signed in (the Tab order is final). */
async function visit(page: Page, path: string, signedIn: boolean) {
  await page.goto(path)
  const account = signedIn ? t('nav.signOut') : t('nav.register')
  await expect(
    page.getByRole('navigation').getByRole(signedIn ? 'button' : 'link', { name: account }),
  ).toBeVisible()
}

/** Press Tab until `target` has focus (fails after `max` presses). */
async function tabTo(page: Page, target: Locator, max = 40) {
  for (let i = 0; i < max; i++) {
    if (await target.evaluate((el) => el === document.activeElement)) return
    await page.keyboard.press('Tab')
  }
  await expect(target).toBeFocused()
}

test('guest: from the home page to an answer, keyboard only', async ({ page }) => {
  await fakeBackend(page)
  await visit(page, '/', false)
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: t('a11y.skipToContent') })).toBeFocused()

  await tabTo(page, page.getByRole('link', { name: t('home.start') }))
  await page.keyboard.press('Enter')
  await expect(
    page.getByRole('heading', { level: 1, name: t('pages.learning.title') }),
  ).toBeFocused()
  await expect(page.getByTestId('tutor-status')).toHaveText(t('tutor.status.idle'))

  await tabTo(page, page.getByRole('textbox', { name: t('tutor.questionLabel') }))
  await page.keyboard.type('အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ')
  await page.keyboard.press('Enter')
  await expect(page.getByTestId('conversation')).toContainText(ANSWER)
  // The screen reader is told the answer (live region).
  await expect(page.getByRole('status')).toContainText(ANSWER)

  await page.keyboard.press('Alt+Shift+KeyL')
  await expect(page.locator('#latest-answer')).toBeFocused()
})

test('create an account, ask, then find it in history and continue it', async ({ page }) => {
  const backend = await fakeBackend(page)
  await visit(page, '/register', false)
  await tabTo(page, page.getByLabel(t('account.username')))
  await page.keyboard.type('test_student')
  await page.keyboard.press('Tab')
  await page.keyboard.type('မောင်စမ်း')
  await page.keyboard.press('Tab')
  await page.keyboard.type('rain falls in june')
  await page.keyboard.press('Enter')

  await expect(
    page.getByRole('heading', { level: 1, name: t('pages.learning.title') }),
  ).toBeFocused()
  await expect(page.getByTestId('saving-note')).toContainText(t('account.savingNote'))

  await tabTo(page, page.getByRole('textbox', { name: t('tutor.questionLabel') }))
  await page.keyboard.type('ဘာကြောင့် အရေးကြီးလဲ')
  await page.keyboard.press('Enter')
  await expect(page.getByTestId('conversation')).toContainText(ANSWER)

  // From the question box: through the page controls, the footer guidance bar, and
  // around to the header navigation (the language switch sits after the nav links).
  await tabTo(page, page.getByRole('link', { name: t('nav.history') }), 40)
  await page.keyboard.press('Enter')
  await expect(
    page.getByRole('heading', { level: 1, name: t('pages.history.title') }),
  ).toBeFocused()
  await tabTo(page, page.getByRole('link', { name: 'အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ။' }))
  await page.keyboard.press('Enter')
  await tabTo(page, page.getByRole('button', { name: t('history.continue') }))
  await page.keyboard.press('Enter')

  await expect(
    page.getByRole('heading', { level: 1, name: t('pages.learning.title') }),
  ).toBeFocused()
  await expect(page.getByTestId('conversation').getByRole('listitem')).toHaveCount(2)
  expect(backend.questions).toEqual(['ဘာကြောင့် အရေးကြီးလဲ'])
})

test('settings: change preferences with the keyboard and save', async ({ page }) => {
  await fakeBackend(page, { signedIn: true })
  await visit(page, '/settings', true)
  const subject = page.getByLabel(t('settings.defaultSubject'))
  await tabTo(page, subject)
  // Native <select>: arrow keys change the value. Biology is the last option, so go up.
  await page.keyboard.press('ArrowUp')
  await expect(subject).toHaveValue('chemistry')

  await tabTo(page, page.getByLabel(t('settings.soundCues')))
  await page.keyboard.press('Space')
  await expect(page.getByLabel(t('settings.soundCues'))).not.toBeChecked()

  await tabTo(page, page.getByRole('button', { name: t('settings.save') }))
  await page.keyboard.press('Enter')
  await expect(page.getByRole('status')).toHaveText(t('settings.saved'))
})

test('a destructive action asks first, and Cancel returns focus', async ({ page }) => {
  await fakeBackend(page, { signedIn: true })
  await visit(page, '/history/c1', true)
  const remove = page.getByRole('button', { name: t('history.delete') })
  await tabTo(page, remove)
  await page.keyboard.press('Enter')
  await expect(page.getByText(t('history.deleteConfirm'))).toBeFocused()
  await page.keyboard.press('Tab') // "Yes, delete"
  await page.keyboard.press('Tab') // "Cancel"
  await expect(page.getByRole('button', { name: t('settings.cancel') })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(remove).toBeFocused()
})

test('sign out from the header', async ({ page }) => {
  await fakeBackend(page, { signedIn: true })
  await visit(page, '/', true)
  await tabTo(page, page.getByRole('button', { name: t('nav.signOut') }))
  await page.keyboard.press('Enter')
  await expect(page.getByRole('link', { name: t('nav.signIn') })).toBeVisible()
  await expect(page.getByRole('status')).toHaveText(t('account.signedOut'))
})
