import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import { EMAIL, PASSWORD, signIn, waitForApi } from './helpers.ts'

const here = path.dirname(fileURLToPath(import.meta.url))
// An invented health export: two weeks of made-up readings.
const EXPORT = path.resolve(here, '../../evals/fixtures/synthetic/signals/export.xml')

/** Remove every series, and its values with it. */
async function emptySignals(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  const rows = ((await (await request.get('/api/v1/signals')).json()) as { series: { key: string }[] }).series
  for (const row of rows) await request.delete(`/api/v1/signals/${row.key}`, { headers })
  await request.post('/api/v1/auth/logout', { headers })
}

function overflows(page: Page): Promise<boolean> {
  return page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)
}

test.use({ viewport: { width: 390, height: 844 } })

test.beforeEach(async ({ request }) => {
  await waitForApi(request)
  await emptySignals(request)
})

test.afterEach(async ({ request }) => {
  await emptySignals(request)
})

test('a value by hand and a health export, brought in twice, on a phone-width screen', async ({ page }) => {
  await signIn(page)
  await page.goto('/signals')
  await expect(page.getByRole('heading', { name: 'Body signals' })).toBeVisible()

  // A measure of the owner's own, made with its first value.
  await page.getByRole('button', { name: 'Add a value' }).click()
  const entry = page.getByRole('form', { name: 'Add a value' })
  await entry.getByLabel('What you measure').fill('Coffee')
  await entry.getByLabel('Unit (optional)').fill('cups')
  await entry.getByLabel('Value').fill('2')
  await entry.getByRole('button', { name: 'Save' }).click()
  const cards = page.getByRole('list', { name: 'Your measures' })
  await expect(cards).toContainText('2 cups')

  // Its own page, and back with Escape.
  await cards.getByRole('link', { name: /Coffee/ }).click()
  await expect(page.getByRole('list', { name: 'Latest values of Coffee' })).toContainText('2 cups')
  await expect(page.getByRole('img', { name: /^Coffee from / })).toBeVisible()
  expect(await overflows(page)).toBe(false)
  await page.keyboard.press('Escape')
  await expect(page).toHaveURL(/\/signals$/)

  // The export is read by the worker. What it brings is listed, and has no card yet.
  const bring = async () => {
    await page.getByRole('button', { name: 'Bring in a file' }).click()
    const form = page.getByRole('form', { name: 'Bring in a file' })
    await form.getByLabel('File').setInputFiles(EXPORT)
    await form.getByRole('button', { name: 'Bring it in' }).click()
    await expect(form).toHaveCount(0)
  }
  await bring()
  const brought = page.getByRole('list', { name: 'Files brought in' })
  await expect(brought.getByRole('listitem').first()).toContainText(/\d+ new values\./, { timeout: 30_000 })
  const waiting = page.getByRole('list', { name: 'Measures that are not shown' })
  await expect(waiting).toContainText('Resting heart rate')
  await expect(cards.getByRole('link', { name: /Steps/ })).toHaveCount(0)

  // The owner shows one and looks at all of it.
  await waiting.getByRole('button', { name: /Show\s*Steps/ }).click()
  await cards.getByRole('link', { name: /Steps/ }).click()
  await page.getByRole('button', { name: 'All', exact: true }).click()
  await expect(page.getByRole('img', { name: /^Steps from / })).toBeVisible()
  expect(await overflows(page)).toBe(false)
  await page.keyboard.press('Escape')

  // The same file again adds nothing.
  await bring()
  await expect(brought.getByRole('listitem').first()).toContainText('Nothing new: every value was already here.', {
    timeout: 30_000,
  })
  await expect(brought.getByRole('listitem').nth(1)).toContainText(/\d+ new values\./)
})
