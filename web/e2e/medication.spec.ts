import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import { MEDICATION } from '../src/features.ts'
import { EMAIL, PASSWORD, meetLjos, signIn, waitForApi } from './helpers.ts'

/** Take the medication list back to empty. Regimens and what was logged go with a substance. */
async function emptyMedication(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  const rows = ((await (await request.get('/api/v1/substances')).json()) as { substances: { id: string }[] }).substances
  for (const row of rows) await request.delete(`/api/v1/substances/${row.id}`, { headers })
  await request.post('/api/v1/auth/logout', { headers })
}

function overflows(page: Page): Promise<boolean> {
  return page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)
}

/** The plain date a number of days before today, on this machine's calendar. */
function daysAgo(days: number): string {
  const at = new Date()
  at.setDate(at.getDate() - days)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}`
}

test.use({ viewport: { width: 390, height: 844 } })
// Medication is away for now (D-130). These run again when the feature is switched back on.
test.skip(!MEDICATION, 'Medication is switched off in web/src/features.ts.')

test.beforeEach(async ({ request }) => {
  await waitForApi(request)
  await emptyMedication(request)
})

test.afterEach(async ({ request }) => {
  await emptyMedication(request)
})

test('a week of a regimen is logged on a phone-width screen', async ({ page }) => {
  await signIn(page)
  await page.goto('/medication')
  await expect(page.getByRole('heading', { name: 'Today' })).toBeVisible()
  await expect(page.getByText('Nothing is scheduled for this day.')).toBeVisible()

  // Something taken twice a day, since six days ago.
  const form = page.getByRole('form', { name: 'Add something you take' })
  await form.getByLabel('Name').fill('Inventol')
  await form.getByLabel('Dose, in your own words').fill('one invented tablet')
  await form.getByRole('button', { name: 'Add a time' }).click()
  await form.getByLabel('Time 2').fill('21:30')
  await form.getByLabel('Since').fill(daysAgo(6))
  await form.getByRole('button', { name: 'Add to the list' }).click()
  await expect(page.getByRole('list', { name: 'What you take now' })).toContainText('one invented tablet')
  expect(await overflows(page)).toBe(false)

  // Home says there is something for today, and names nothing.
  await page.goto('/')
  await expect(page.getByRole('link', { name: /Medication\s*For today/ })).toBeVisible()
  await page.goto('/medication')

  // Seven days, today first, both doses of each.
  const outcomes = ['Taken', 'Taken', 'Late', 'Taken', 'Skipped', 'Taken', 'Taken']
  for (let day = 0; day < 7; day += 1) {
    const morning = page.getByRole('group', { name: 'Inventol at 08:00' })
    const evening = page.getByRole('group', { name: 'Inventol at 21:30' })
    await expect(morning.getByRole('button', { name: 'Taken' })).toHaveAttribute('aria-pressed', 'false')
    await morning.getByRole('button', { name: outcomes[day] ?? 'Taken' }).click()
    await expect(morning.getByRole('button', { name: outcomes[day] ?? 'Taken' })).toHaveAttribute('aria-pressed', 'true')
    await evening.getByRole('button', { name: 'Taken' }).click()
    await expect(evening.getByRole('button', { name: 'Taken' })).toHaveAttribute('aria-pressed', 'true')
    expect(await overflows(page)).toBe(false)
    if (day < 6) {
      await page.getByRole('button', { name: 'Day before' }).click()
      await expect(page.getByRole('heading', { name: 'Today' })).toHaveCount(0)
    }
  }

  // The day before the regimen began has nothing, and says nothing more.
  await page.getByRole('button', { name: 'Day before' }).click()
  await expect(page.getByText('Nothing is scheduled for this day.')).toBeVisible()

  // What was logged is still there, and home no longer brings today up.
  await page.getByRole('button', { name: 'Today', exact: true }).click()
  await expect(page.getByRole('group', { name: 'Inventol at 08:00' }).getByRole('button', { name: 'Taken' })).toHaveAttribute('aria-pressed', 'true')
  await page.goto('/')
  await expect(page.getByRole('link', { name: 'Check-in' }).first()).toBeVisible()
  await expect(page.getByRole('link', { name: /Medication\s*For today/ })).toHaveCount(0)

  // A change of dose keeps the earlier regimen.
  await page.goto('/medication')
  await page.getByRole('list', { name: 'What you take now' }).getByRole('button', { name: 'Change the dose' }).click()
  const change = page.getByRole('form', { name: 'Change the dose of Inventol' })
  await change.getByLabel('New dose, in your own words').fill('two invented tablets')
  await change.getByRole('button', { name: 'Save the change' }).click()
  await expect(page.getByRole('list', { name: 'What you take now' })).toContainText('two invented tablets')
  await expect(page.getByText('Earlier (1)')).toBeVisible()
  expect(await overflows(page)).toBe(false)

  // The history for the prescriber: both regimens, and what was logged as counts.
  await page.getByRole('link', { name: 'Open the history' }).click()
  const regimens = page.getByRole('list', { name: 'Regimens in this period' })
  await expect(regimens.getByRole('listitem')).toHaveCount(2)
  await expect(regimens).toContainText('one invented tablet')
  await expect(regimens).toContainText('two invented tablets')
  // Fourteen doses were logged: eleven taken, one late and one skipped in the mornings, one a day.
  const first = regimens.getByRole('listitem').filter({ hasText: 'one invented tablet' })
  await expect(first.getByText('Logged as late').locator('xpath=following-sibling::dd[1]')).toHaveText('1')
  await expect(first.getByText('Logged as skipped').locator('xpath=following-sibling::dd[1]')).toHaveText('1')
  await expect(page.getByRole('button', { name: 'Print or save as PDF' })).toBeEnabled()
  expect(await overflows(page)).toBe(false)
})

test('a dose told to Ljós is logged with one tap', async ({ page, request }) => {
  await meetLjos(request)
  await signIn(page)
  await page.goto('/medication')
  const form = page.getByRole('form', { name: 'Add something you take' })
  await form.getByLabel('Name').fill('Inventol')
  await form.getByLabel('Dose, in your own words').fill('one invented tablet')
  await form.getByRole('button', { name: 'Add to the list' }).click()
  await expect(page.getByRole('group', { name: 'Inventol at 08:00' })).toBeVisible()

  await page.goto('/talk')
  const box = page.getByLabel('Write to Ljós')
  await box.fill('I took my Inventol this morning, and it was an invented kind of day.')
  await box.press('Enter')
  await expect(page.getByRole('list', { name: 'Log a dose' })).toContainText('Log it? Inventol, one invented tablet: taken')
  expect(await overflows(page)).toBe(false)
  await page.getByRole('button', { name: 'Log Inventol as taken' }).click()
  await expect(page.getByText('Logged: Inventol.')).toBeVisible()
  // Leave no conversation open for the specs that follow.
  await page.getByRole('button', { name: 'End conversation' }).click()
  await expect(page.getByText('This conversation has ended.')).toBeVisible()

  await page.goto('/medication')
  await expect(page.getByRole('group', { name: 'Inventol at 08:00' }).getByRole('button', { name: 'Taken' })).toHaveAttribute('aria-pressed', 'true')
})
