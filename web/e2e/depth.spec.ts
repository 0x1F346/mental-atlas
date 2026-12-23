import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import { EMAIL, meetLjos, PASSWORD, REVIEW_OFF, removeTestSources, setReviewModes, signIn, TITLE_PREFIX, waitForApi } from './helpers.ts'

// M29: a stance chosen for a conversation, a framework's terms over the map, and the network view.
const here = path.dirname(fileURLToPath(import.meta.url))
const fixture = JSON.parse(
  readFileSync(path.resolve(here, '../../evals/analysis/reviews_and_calls.json'), 'utf8'),
) as { sources: { title: string; occurred_at: string; data: unknown }[] }

async function anAtlas(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  const source = fixture.sources[0]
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
  await request.post('/api/v1/auth/logout', { headers })
}

function overflows(page: Page): Promise<boolean> {
  return page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)
}

let reviewBefore: Awaited<ReturnType<typeof setReviewModes>> | null = null

test.beforeEach(async ({ request }) => {
  await waitForApi(request)
  await removeTestSources(request)
  reviewBefore = await setReviewModes(request, REVIEW_OFF)
})

test.afterEach(async ({ request }) => {
  await removeTestSources(request)
  if (reviewBefore) await setReviewModes(request, reviewBefore)
})

test('the network view draws the concepts, and a chosen one shows what it is related to', async ({ page, request }) => {
  await anAtlas(request)
  await page.setViewportSize({ width: 390, height: 844 })
  await signIn(page)
  await page.goto('/atlas/network')

  await expect(page.getByRole('heading', { level: 1, name: 'Network' })).toBeVisible()
  const drawing = page.getByRole('group', { name: 'Network of concepts' })
  const dots = drawing.getByRole('button')
  await expect(dots.first()).toBeVisible()
  expect(await dots.count()).toBeGreaterThan(2)
  await expect(page.getByTestId('network-count')).toContainText('concepts')
  expect(await overflows(page)).toBe(false)

  await dots.first().focus()
  await page.keyboard.press('Enter')
  const chosen = page.getByRole('region', { name: 'Chosen concept' })
  await expect(chosen.getByRole('link', { name: /Open in the atlas/ })).toBeVisible()
  expect(await overflows(page)).toBe(false)
})

test('a framework switched on over the map names the kinds of concept its own way', async ({ page, request }) => {
  await anAtlas(request)
  await signIn(page)
  await page.goto('/atlas')

  // The filters are folded away on a narrow screen and open on a wide one.
  const types = page.getByRole('group', { name: 'Filter by type' })
  await expect(types).toBeAttached({ timeout: 30_000 })
  const lenses = page.getByRole('group', { name: 'Framework terms' })
  await expect(lenses).toBeAttached()
  if (!(await lenses.isVisible())) await page.getByRole('button', { name: /^Filters/ }).click()
  await expect(types.getByRole('button', { name: 'Feeling', exact: true })).toBeVisible()

  await lenses.getByRole('button', { name: 'Cognitive behavioural therapy' }).click()
  await expect(types.getByRole('button', { name: 'Feeling · Emotion' })).toBeVisible()

  await lenses.getByRole('button', { name: 'Cognitive behavioural therapy' }).click()
  await expect(types.getByRole('button', { name: 'Feeling', exact: true })).toBeVisible()
})

test('the owner picks a stance for a conversation, and it is kept', async ({ page, request }) => {
  await meetLjos(request)
  await signIn(page)
  await page.getByRole('link', { name: 'Talk with Ljós' }).click()
  const input = page.getByLabel('Write to Ljós')
  await expect(input).toBeVisible()
  const endButton = page.getByRole('button', { name: 'End conversation' })
  if (await endButton.isVisible().catch(() => false)) {
    await endButton.click()
    await page.getByRole('link', { name: 'Start a new one' }).click()
  }

  const picker = page.getByLabel('Ljós as')
  await expect(picker).toHaveValue('mirror')
  await picker.selectOption('challenger')
  await expect(page.getByText('Tests what you say against what your atlas holds.')).toBeVisible()
  await input.fill('An invented line about a long week.')
  await input.press('Enter')
  await expect(page.getByRole('list', { name: 'Conversation' }).getByRole('listitem')).toHaveCount(2)

  await page.reload()
  await expect(page.getByLabel('Ljós as')).toHaveValue('challenger')
  await page.getByRole('button', { name: 'End conversation' }).click()
})
