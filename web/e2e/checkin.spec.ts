import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { expect, test, type APIRequestContext } from '@playwright/test'

import { openToday, EMAIL, meetLjos, PASSWORD, signIn, waitForApi, openAtlas } from './helpers.ts'

const here = path.dirname(fileURLToPath(import.meta.url))
const fixture = JSON.parse(
  readFileSync(path.resolve(here, '../../evals/fixtures/synthetic/journal_one.transcript.json'), 'utf8'),
) as { paragraphs: string[] }
const NOTE = fixture.paragraphs.slice(0, 2).join(' ')

/** Retract the sources that check-in notes became, so later specs meet the atlas they expect. */
async function removeCheckInNotes(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  const sources = (await (await request.get('/api/v1/sources')).json()) as { id: string; kind: string }[]
  for (const source of sources.filter((row) => row.kind === 'check_in')) {
    await request.delete(`/api/v1/sources/${source.id}`, { headers })
  }
  await request.post('/api/v1/auth/logout', { headers })
}

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
})

test.afterEach(async ({ request }) => {
  await removeCheckInNotes(request)
})

// M13's done-when: a check-in takes under 30 seconds on a phone-width screen and its note
// reaches the atlas. Review is on for check-in notes, so the note reaches it through the
// review window.
test('a check-in on a phone, and its note on the map after review', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await signIn(page)

  // From the atlas, by what is for today.
  const started = Date.now()
  await (await openToday(page)).getByRole('link', { name: /How are you today\?/ }).click()
  await expect(page).toHaveURL(/\/check-in$/)
  await page.getByRole('radio', { name: 'Mood: Okay, 3 of 5' }).check({ force: true })
  await page.getByRole('radio', { name: 'Energy: Okay, 3 of 5' }).check({ force: true })
  await page.getByText('Sleep, tags, a few words').click()
  await page.getByLabel('Hours of sleep').fill('5.5')
  await page.getByLabel('Tags').fill('offsite')
  await page.getByRole('button', { name: 'Add', exact: true }).click()
  await page.getByLabel(/A few words/).fill(NOTE)
  expect(await page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)).toBe(false)
  await page.screenshot({ path: testInfo.outputPath('check-in-390.png'), fullPage: true })
  await page.getByRole('button', { name: 'Save check-in' }).click()
  await expect(page.getByRole('status')).toContainText('Saved.')
  // A script is faster than a thumb; this only holds the flow to a handful of steps.
  expect(Date.now() - started).toBeLessThan(30_000)

  // Today's check-in is no longer offered.
  await page.getByRole('link', { name: 'Home', exact: true }).click()
  await expect(page).toHaveURL(/\/atlas$/)
  await expect(async () => {
    const today = page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: /^For today/ })
    // The button goes once nothing is left for today, perhaps between these two looks: then look again.
    const soon = { timeout: 2_000 }
    if ((await today.count()) > 0 && (await today.getAttribute('aria-expanded', soon)) !== 'true') await today.click(soon)
    await expect(page.getByRole('link', { name: /How are you today\?/ })).toHaveCount(0)
  }).toPass()

  // The note waits in review; nothing of it is in the atlas until the owner commits.
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.goto('/sources')
  await page.getByRole('link', { name: /Check-in note/ }).click()
  await expect(page.getByTestId('source-status')).toHaveText('Needs you: review what was found', {
    timeout: 60_000,
  })
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: /^Review/ }).click()
  await page.getByRole('link', { name: /Check-in note/ }).click()
  await page.getByRole('button', { name: 'Approve all remaining' }).click()
  await page.getByRole('button', { name: 'Commit to the atlas' }).click()
  await page.goto('/sources')
  await page.getByRole('link', { name: /Check-in note/ }).click()
  await expect(page.getByTestId('source-status')).toHaveText('Ready', { timeout: 60_000 })
  await openAtlas(page)
  const map = page.getByRole('group', { name: 'Map of your atlas' })
  await page.getByRole('button', { name: /^Filters/ }).click()
  await page.getByRole('combobox', { name: 'Source' }).selectOption({ label: 'Check-in note' })
  await expect(map.getByRole('button', { name: /^Sensation: stomach in knots/ })).toHaveCount(1)
})

test('a check-in from the conversation', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await signIn(page)
  await page.goto('/talk')
  await page.getByRole('button', { name: 'Check in' }).click()
  await page.getByRole('radio', { name: 'Mood: Good, 4 of 5' }).check({ force: true })
  await page.getByRole('radio', { name: 'Energy: Good, 4 of 5' }).check({ force: true })
  expect(await page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)).toBe(false)
  await page.getByRole('button', { name: 'Save check-in' }).click()
  await expect(page.getByText('Checked in.')).toBeVisible()
  await expect(page.getByLabel('Write to Ljós')).toBeVisible()
})

// M13-T3: the chart, looked at with invented check-ins over four weeks, some days without one.
test('mood and energy are charted at phone and desktop width', async ({ page, request }, testInfo) => {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  // Days ago, mood, energy. Nothing low in the last days, so later specs meet Ljós as usual.
  const invented = [
    [26, 2, 2], [25, 2, 3], [23, 3, 3], [22, 1, 2], [18, 3, 4], [17, 4, 4], [16, 4, 3],
    [12, 3, 3], [11, 3, 5], [7, 4, 4], [6, 5, 4], [4, 4, 4], [3, 3, 2], [2, 4, 3], [1, 4, 5],
  ]
  for (const [daysAgo, mood, energy] of invented) {
    const at = new Date(Date.now() - (daysAgo as number) * 86_400_000).toISOString()
    const made = await request.post('/api/v1/check-ins', { data: { at, mood, energy }, headers })
    expect(made.ok()).toBeTruthy()
  }
  await request.post('/api/v1/auth/logout', { headers })

  await signIn(page)
  for (const width of [390, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/check-in')
    const chart = page.getByRole('img', { name: /^Mood and energy from / })
    await expect(chart).toBeVisible()
    await expect(page.locator('[data-series="mood"] .chart-mark')).not.toHaveCount(0)
    expect(await page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)).toBe(false)
    // The readout follows the pointer and gives both values at once.
    await chart.scrollIntoViewIfNeeded()
    const box = await chart.boundingBox()
    if (!box) throw new Error('the chart has no box')
    await page.mouse.move(box.x + box.width * 0.6, box.y + box.height / 2)
    await expect(page.locator('.chart-readout')).toContainText('Mood')
    await expect(page.locator('.chart-readout')).toContainText('Energy')
    await page.screenshot({ path: testInfo.outputPath(`chart-${width}.png`), fullPage: true })
  }
})
