import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import { EMAIL, PASSWORD, REVIEW_OFF, removeTestSources, setReviewModes, signIn, TITLE_PREFIX, waitForApi, openToday } from './helpers.ts'

const here = path.dirname(fileURLToPath(import.meta.url))
const fixture = JSON.parse(
  readFileSync(path.resolve(here, '../../evals/analysis/reviews_and_calls.json'), 'utf8'),
) as { sources: { title: string; occurred_at: string; data: unknown }[] }
const DAY = 86_400_000

interface Listed {
  reviews: { id: string; kind: string }[]
  building: boolean
}

async function session(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  return { 'x-csrf-token': (await login.json()).csrf_token as string }
}

/** One invented sitting dated yesterday, then a weekly review asked for and built. */
async function aWeekWithAReview(request: APIRequestContext) {
  const headers = await session(request)
  const source = fixture.sources[0]
  const made = await request.post('/api/v1/sources', {
    headers,
    data: {
      kind: 'test_data',
      title: `${TITLE_PREFIX}${source.title}`,
      occurred_at: new Date(Date.now() - DAY).toISOString(),
      test_data: source.data,
    },
  })
  expect(made.status()).toBe(201)
  const id = ((await made.json()) as { source: { id: string } }).source.id
  await expect
    .poll(async () => ((await (await request.get(`/api/v1/sources/${id}`)).json()) as { status: string }).status, {
      timeout: 60_000,
    })
    .toBe('ready')
  expect((await request.post('/api/v1/reviews', { headers, data: { kind: 'weekly_review' } })).status()).toBe(202)
  await expect
    .poll(
      async () => {
        const listed = (await (await request.get('/api/v1/reviews')).json()) as Listed
        return !listed.building && listed.reviews.length > 0
      },
      { timeout: 60_000 },
    )
    .toBe(true)
  await request.post('/api/v1/auth/logout', { headers })
}

async function clearFlags(request: APIRequestContext) {
  const headers = await session(request)
  const listed = (await (await request.get('/api/v1/therapy/flags')).json()) as { flags: { id: string }[] }
  for (const flag of listed.flags) await request.delete(`/api/v1/therapy/flags/${flag.id}`, { headers })
  // Whatever review is left is marked as opened, so home in other tests does not offer it.
  await request.post('/api/v1/reviews/seen', { headers, data: { until: new Date().toISOString() } })
  await request.post('/api/v1/auth/logout', { headers })
}

function overflows(page: Page): Promise<boolean> {
  return page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)
}

let reviewBefore: Awaited<ReturnType<typeof setReviewModes>> | null = null

test.use({ viewport: { width: 390, height: 844 } })

test.beforeEach(async ({ request }) => {
  await waitForApi(request)
  await removeTestSources(request)
  reviewBefore = await setReviewModes(request, REVIEW_OFF)
})

test.afterEach(async ({ request }) => {
  await clearFlags(request)
  await removeTestSources(request)
  if (reviewBefore) await setReviewModes(request, reviewBefore)
})

// M28: a review is offered on home when new, every line shows what it rests on, and a
// line becomes a note for therapy.
test('a new review is on home, shows what each line rests on, and a line of it goes to therapy', async ({ page, request }) => {
  await aWeekWithAReview(request)
  await signIn(page)
  await page.goto('/')

  await (await openToday(page)).getByRole('link', { name: /Your week in review/ }).click()
  await expect(page.getByRole('heading', { level: 1, name: /^Week to / })).toBeVisible()
  const came = page.getByRole('region', { name: 'What came up' })
  await expect(came.getByText(/^Rests on \d+ things?$/).first()).toBeVisible()
  await expect(page.getByText('Built from your atlas without AI.')).toBeVisible()
  await expect(page.getByRole('region', { name: 'One thing to consider' })).toBeVisible()
  expect(await overflows(page)).toBe(false)

  await came.getByRole('button', { name: 'Bring to therapy: this line' }).first().click()
  await expect(came.getByRole('button', { name: 'Flagged for therapy: this line' })).toHaveCount(1)

  // Opening it took it off what is for today.
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible()
  await expect(async () => {
    const today = page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: /^For today/ })
    if ((await today.count()) > 0 && (await today.getAttribute('aria-expanded')) !== 'true') await today.click()
    await expect(page.getByRole('link', { name: /Your week in review/ })).toHaveCount(0)
  }).toPass()

  await page.goto('/therapy')
  const flagged = page.getByRole('list', { name: 'Flagged to bring up' })
  await expect(flagged).toContainText('A line of a review')
  expect(await overflows(page)).toBe(false)

  // The list, reached from the menu.
  await page.goto('/reviews')
  await expect(page.getByRole('heading', { level: 1, name: 'Looking back' })).toBeVisible()
  await expect(page.getByRole('list', { name: 'Reviews' }).getByRole('link').first()).toHaveText(/^Week to /)
  await expect(page.getByText(/are not sent anywhere/)).toBeVisible()
  expect(await overflows(page)).toBe(false)
})

test('the schedules are in settings, and the backup starts switched off', async ({ page }) => {
  await signIn(page)
  await page.goto('/settings')
  await expect(page.getByLabel('A review of the week')).toBeChecked()
  await expect(page.getByLabel('A review of the month')).toBeChecked()
  await expect(page.getByLabel('A backup of the database on this machine')).not.toBeChecked()
  expect(await overflows(page)).toBe(false)
})
