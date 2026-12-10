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

  // A series of the owner's own, and one value for it.
  const add = page.getByRole('form', { name: 'Add a series' })
  await add.getByLabel('What it measures').fill('Coffee')
  await add.getByLabel('Unit (optional)').fill('cups')
  await add.getByRole('button', { name: 'Add this series' }).click()
  const entry = page.getByRole('form', { name: 'Enter a value' })
  await entry.getByLabel('Value (cups)').fill('2')
  await entry.getByRole('button', { name: 'Save this value' }).click()
  await expect(page.getByRole('list', { name: 'Latest values of Coffee' })).toContainText('2 cups')
  await expect(page.getByRole('img', { name: /^Coffee from / })).toBeVisible()

  // The export is read by the worker. What it brings is listed, and is not charted yet.
  const files = page.getByRole('form', { name: 'Bring a file in' })
  await files.getByLabel(/^File/).setInputFiles(EXPORT)
  await files.getByRole('button', { name: 'Send this file' }).click()
  const brought = page.getByRole('list', { name: 'Files brought in' })
  await expect(brought.getByRole('listitem').first()).toContainText(/\d+ new values\./, { timeout: 30_000 })
  const series = page.getByRole('list', { name: 'Your series' })
  await expect(series).toContainText('Resting heart rate')
  await expect(series).toContainText('From a health export')
  await expect(page.getByRole('heading', { name: /^Steps/, level: 3 })).toHaveCount(0)

  // The owner switches one on and looks at all of it.
  // The switch is saved before it shows as on.
  await page.getByRole('checkbox', { name: /Chart\s*Steps/ }).click()
  await expect(page.getByRole('checkbox', { name: /Chart\s*Steps/ })).toBeChecked()
  await page.getByRole('button', { name: 'Everything' }).click()
  await expect(page.getByRole('img', { name: /^Steps from / })).toBeVisible()
  expect(await overflows(page)).toBe(false)

  // The same file again adds nothing.
  await files.getByLabel(/^File/).setInputFiles(EXPORT)
  await files.getByRole('button', { name: 'Send this file' }).click()
  await expect(brought.getByRole('listitem').first()).toContainText('Nothing new: every value was already here.', {
    timeout: 30_000,
  })
  await expect(brought.getByRole('listitem').nth(1)).toContainText(/\d+ new values\./)
})
