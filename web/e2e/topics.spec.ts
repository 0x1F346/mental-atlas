import { expect, test, type Page } from '@playwright/test'

import { fromPersonMenu, signIn, waitForApi } from './helpers.ts'

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
})

/** Choose a preference for one part of life and wait until the server has stored it. */
async function choose(page: Page, area: string, value: string) {
  const saved = page.waitForResponse(
    (response) => response.url().endsWith('/api/v1/topics') && response.request().method() === 'PUT',
  )
  await page.locator('.over').getByLabel(area, { exact: true }).selectOption(value)
  expect((await saved).ok()).toBeTruthy()
  await expect(page.locator('.over').getByLabel(area, { exact: true })).toHaveValue(value)
}

test('a part of life is put off limits in Settings, stays so, and is lifted again', async ({ page }) => {
  await signIn(page)
  await fromPersonMenu(page, 'Settings')
  await expect(page.getByRole('heading', { name: 'What Ljós asks about' })).toBeVisible()

  await expect(page.getByLabel('Family', { exact: true })).toHaveValue('')
  await choose(page, 'Family', 'not_now')
  await choose(page, 'Work & Interests', 'welcome')

  // It is stored, not only shown: it is there after a reload.
  await page.reload()
  await expect(page.getByLabel('Family', { exact: true })).toHaveValue('not_now')
  await expect(page.locator('.over').getByLabel('Work & Interests', { exact: true })).toHaveValue('welcome')
  await expect(page.getByLabel('Love', { exact: true })).toHaveValue('')

  // Lifted, so later specs meet nothing off limits.
  await choose(page, 'Family', '')
  await choose(page, 'Work & Interests', '')
  await page.reload()
  await expect(page.getByLabel('Family', { exact: true })).toHaveValue('')
  await expect(page.locator('.over').getByLabel('Work & Interests', { exact: true })).toHaveValue('')
})
