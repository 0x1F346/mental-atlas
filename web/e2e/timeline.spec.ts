import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import { EMAIL, PASSWORD, signIn, waitForApi } from './helpers.ts'

const DAY = 86_400_000

function day(daysAgo: number): string {
  const at = new Date(Date.now() - daysAgo * DAY)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}`
}

async function session(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  return { 'x-csrf-token': (await login.json()).csrf_token as string }
}

/** Take away what this spec makes: series, what is taken, calendars. A check-in has
 * no route that removes it, so those stay, as they do after the check-in spec. */
async function empty(request: APIRequestContext) {
  const headers = await session(request)
  const series = (await (await request.get('/api/v1/signals')).json()) as { series: { key: string }[] }
  for (const row of series.series) await request.delete(`/api/v1/signals/${row.key}`, { headers })
  const substances = (await (await request.get('/api/v1/substances')).json()) as { substances: { id: string }[] }
  for (const row of substances.substances) await request.delete(`/api/v1/substances/${row.id}`, { headers })
  const feeds = (await (await request.get('/api/v1/calendar-feeds')).json()) as { feeds: { id: string }[] }
  for (const row of feeds.feeds) await request.delete(`/api/v1/calendar-feeds/${row.id}`, { headers })
  await request.post('/api/v1/auth/logout', { headers })
}

/** Three months of invented data: a check-in and a night's sleep every third day, and
 * something taken whose dose changed half way. */
async function threeMonths(request: APIRequestContext) {
  const headers = await session(request)
  const made = await request.post('/api/v1/signals', { headers, data: { name: 'Sleep', unit: 'h' } })
  expect(made.ok()).toBeTruthy()
  const key = ((await made.json()) as { key: string }).key
  for (let ago = 88; ago >= 1; ago -= 3) {
    const at = new Date(Date.now() - ago * DAY).toISOString()
    const checkIn = await request.post('/api/v1/check-ins', {
      headers,
      data: { at, mood: 2 + (ago % 3), energy: 1 + (ago % 4) },
    })
    expect(checkIn.ok()).toBeTruthy()
    const point = await request.post(`/api/v1/signals/${key}/points`, { headers, data: { at, value: 6 + (ago % 5) / 2 } })
    expect(point.ok()).toBeTruthy()
  }
  const substance = await request.post('/api/v1/substances', { headers, data: { name: 'Inventol' } })
  const substanceId = ((await substance.json()) as { id: string }).id
  const schedule = { kind: 'daily', times: ['08:00'], weekdays: [] }
  const first = await request.post('/api/v1/regimens', {
    headers,
    data: { substance_id: substanceId, dose_text: 'one invented tablet', schedule, started_on: day(80) },
  })
  expect(first.ok()).toBeTruthy()
  const changed = await request.post('/api/v1/regimens', {
    headers,
    data: {
      substance_id: substanceId,
      dose_text: 'two invented tablets',
      schedule,
      started_on: day(40),
      replaces: ((await first.json()) as { id: string }).id,
    },
  })
  expect(changed.ok()).toBeTruthy()
  await request.post('/api/v1/auth/logout', { headers })
}

function overflows(page: Page): Promise<boolean> {
  return page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)
}

test.beforeEach(async ({ request }) => {
  await waitForApi(request)
  await empty(request)
})

test.afterEach(async ({ request }) => {
  await empty(request)
})

test('mood, a body series and regimen changes are seen together over three months', async ({ page, request }) => {
  await threeMonths(request)
  await signIn(page)
  await page.getByRole('link', { name: 'Timeline' }).click()
  await expect(page.getByRole('heading', { name: 'Timeline', level: 1 })).toBeVisible()
  await expect(page.getByRole('button', { name: '90 days' })).toHaveAttribute('aria-pressed', 'true')

  // Both charts, on the same three months.
  await expect(page.getByRole('img', { name: /^Mood and energy from / })).toBeVisible()
  await expect(page.getByRole('img', { name: /^Sleep from .*in h/ })).toBeVisible()

  // The start and the change of dose are marked on each chart, and said in words.
  const marked = page.getByRole('list', { name: 'Marked on the chart' })
  await expect(marked).toHaveCount(2)
  for (const list of await marked.all()) {
    await expect(list).toContainText('Started: Inventol, one invented tablet')
    await expect(list).toContainText('Dose changed: Inventol, one invented tablet → two invented tablets')
  }
  await expect(page.locator('.chart-plot line.chart-marker')).toHaveCount(4)

  // And they are on the line under the charts.
  await expect(page.locator('li[data-kind="regimen_changed"]')).toContainText('Inventol')
  await expect(page.locator('li[data-kind="regimen_started"]')).toContainText('one invented tablet')

  // The same markers on the signals page's own chart.
  await page.goto('/signals')
  await expect(page.getByRole('img', { name: /^Sleep from / })).toBeVisible()
  await expect(page.getByRole('list', { name: 'Marked on the chart' })).toContainText('Dose changed: Inventol')
})

test('the owner’s calendar is read and shown, on a phone-width screen', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await signIn(page)
  await page.goto('/atlas/timeline')
  await page.getByText('Add a calendar').click()
  const form = page.getByRole('form', { name: 'Add a calendar' })
  // The scratch stack answers with an invented calendar and reaches nothing.
  await form.getByLabel('Calendar address').fill('webcal://calendar.invalid/private/an-invented-key/basic.ics')
  await form.getByLabel('Name (optional)').fill('Mine')
  await form.getByRole('button', { name: 'Add this calendar' }).click()
  const calendars = page.getByRole('list', { name: 'Your calendars' })
  await expect(calendars).toContainText(/Last read /, { timeout: 30_000 })
  await expect(calendars).not.toContainText('an-invented-key')
  await expect(page.locator('li[data-kind="calendar"]').filter({ hasText: 'An invented appointment' })).toBeVisible()
  await expect(page.getByRole('list', { name: 'Coming up' })).toContainText('An invented day out')
  expect(await overflows(page)).toBe(false)
})
