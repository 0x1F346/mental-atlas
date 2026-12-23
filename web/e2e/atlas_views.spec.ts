import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { expect, test, type APIRequestContext } from '@playwright/test'

import { EMAIL, meetLjos, PASSWORD, removeTestSources, REVIEW_OFF, setReviewModes, signIn, TITLE_PREFIX, waitForApi } from './helpers.ts'

// The analysis scorecard's invented graph: three sittings with two recurring sequences.
const here = path.dirname(fileURLToPath(import.meta.url))
const fixture = JSON.parse(
  readFileSync(path.resolve(here, '../../evals/analysis/reviews_and_calls.json'), 'utf8'),
) as { sources: { title: string; occurred_at: string; data: unknown }[] }

let reviewModes: Awaited<ReturnType<typeof setReviewModes>> | null = null

/** Add the three sittings and wait until the analysis jobs have found their patterns. */
async function buildAtlas(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  for (const source of fixture.sources) {
    const made = await request.post('/api/v1/sources', {
      headers,
      data: { kind: 'test_data', title: `${TITLE_PREFIX}${source.title}`, occurred_at: source.occurred_at, test_data: source.data },
    })
    expect(made.status()).toBe(201)
    const id = ((await made.json()) as { source: { id: string } }).source.id
    await expect
      .poll(async () => ((await (await request.get(`/api/v1/sources/${id}`)).json()) as { status: string }).status, {
        timeout: 60_000,
      })
      .toBe('ready')
  }
  await expect
    .poll(async () => ((await (await request.get('/api/v1/patterns')).json()) as unknown[]).length, { timeout: 60_000 })
    .toBe(2)
  await expect
    .poll(async () => ((await (await request.get('/api/v1/blind-spots')).json()) as unknown[]).length, { timeout: 60_000 })
    .toBe(2)
  await request.post('/api/v1/auth/logout', { headers })
}

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
  await removeTestSources(request)
  reviewModes = await setReviewModes(request, REVIEW_OFF)
  await buildAtlas(request)
})

test.afterAll(async ({ request }) => {
  await removeTestSources(request)
  if (reviewModes) await setReviewModes(request, reviewModes)
})

test('a pattern card is backed by events from two sources and opens to its quotes', async ({ page }) => {
  await signIn(page)
  await page.goto('/atlas/patterns')
  const card = page.getByRole('article', { name: 'Pattern: dread, then going quiet, then relief' })
  await expect(card).toBeVisible()
  await expect(card.getByTestId('status-line')).toContainText('Hypothesis')
  await expect(card).toContainText('Seen in 2 events, from 2 sources.')
  await card.getByRole('button', { name: 'Show the events and quotes' }).click()
  const january = card.getByRole('list', { name: 'Quotes behind Review with Dana, January' })
  const february = card.getByRole('list', { name: 'Quotes behind Review with Dana, February' })
  await expect(january.locator('blockquote').first()).toBeVisible()
  await expect(february.locator('blockquote').first()).toBeVisible()
  await expect(january).toContainText('Invented sitting one')
  await expect(february).toContainText('Invented sitting two')

  // A blind spot says what it is: an observation or a hypothesis.
  const spot = page.getByRole('article', { name: 'Blind spot: I will be found out' })
  await expect(spot.getByTestId('status-line')).toContainText('Observed')
  // A step leads to the map, on that concept's own quotes.
  await card.getByRole('link', { name: 'Feeling: dread' }).click()
  await expect(page.getByRole('complementary', { name: 'Evidence' }).getByRole('heading', { name: 'dread' })).toBeVisible()
})

test('the map draws themes and routes, and a marker opens its card', async ({ page }) => {
  await signIn(page)
  await page.goto('/atlas')
  await page.getByRole('button', { name: /^Filters/ }).click()
  const inferred = page.getByRole('group', { name: 'Inferred' })
  await expect(inferred.getByRole('button', { name: 'Themes · 2' })).toBeVisible()
  await expect(page.locator('.constellation[data-theme]')).toHaveCount(2)
  await expect(page.locator('.constellation[data-theme]').first()).toHaveAccessibleName(/hypothesis/)
  await expect(page.locator('button.route')).toHaveCount(2)

  const marker = page.getByRole('button', { name: /^Blind spot: I will be found out/ })
  await marker.focus()
  await page.keyboard.press('Enter')
  const panel = page.getByRole('complementary', { name: 'Blind spot' })
  await expect(panel.getByTestId('status-line')).toContainText('Observed')
  await panel.getByRole('button', { name: /See the quotes/ }).click()
  await expect(page.getByRole('complementary', { name: 'Evidence' }).getByRole('heading', { name: 'I will be found out' })).toBeVisible()

  await page.getByRole('button', { name: /^Pattern: guilt, then saying yes/ }).focus()
  await page.keyboard.press('Enter')
  const pattern = page.getByRole('complementary', { name: 'Pattern' })
  await expect(pattern.locator('blockquote').first()).toBeVisible()

  await inferred.getByRole('button', { name: /^Patterns/ }).click()
  await expect(page.locator('button.route')).toHaveCount(0)
})
