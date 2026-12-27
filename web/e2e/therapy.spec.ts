import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import { EMAIL, PASSWORD, REVIEW_OFF, TITLE_PREFIX, openAddSource, openWay, removeTestSources, setReviewModes, signIn, waitForApi } from './helpers.ts'

const here = path.dirname(fileURLToPath(import.meta.url))
const RECORDING = path.resolve(here, '../../evals/fixtures/synthetic/audio/two_voice_session.m4a')

/** Take the therapy hub back to empty: appointments, homework and flags. */
async function emptyHub(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  const lists: [string, string, string][] = [
    ['/api/v1/therapy/flags', 'flags', '/api/v1/therapy/flags'],
    ['/api/v1/homework', 'homework', '/api/v1/homework'],
    ['/api/v1/therapy/appointments', 'appointments', '/api/v1/therapy/appointments'],
  ]
  for (const [list, key, item] of lists) {
    const rows = ((await (await request.get(list)).json()) as Record<string, { id: string }[]>)[key] ?? []
    for (const row of rows) await request.delete(`${item}/${row.id}`, { headers })
  }
  await request.post('/api/v1/auth/logout', { headers })
}

function overflows(page: Page): Promise<boolean> {
  return page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)
}

/** A time three days ahead, as a datetime-local field takes it. */
function inThreeDays(): string {
  const at = new Date(Date.now() + 3 * 24 * 60 * 60 * 1000)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}T10:00`
}

// Review is switched off so that the session reaches the atlas, and its summary is
// written, without the review window, which has its own specs.
let reviewModes: Awaited<ReturnType<typeof setReviewModes>> | null = null

test.beforeEach(async ({ request }) => {
  await waitForApi(request)
  await removeTestSources(request)
  await emptyHub(request)
  reviewModes = await setReviewModes(request, REVIEW_OFF)
})

test.afterEach(async ({ request }) => {
  await emptyHub(request)
  await removeTestSources(request)
  if (reviewModes) await setReviewModes(request, reviewModes)
})

test('a session gets a summary, a line of it is flagged, and the brief for the next appointment holds it', async ({ page }) => {
  await signIn(page)
  await openAddSource(page)
  await page.getByLabel('Title').fill(`${TITLE_PREFIX}therapy hub session`)
  await page.getByLabel('Audio or video file').setInputFiles(RECORDING)
  await page.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(page.getByTestId('source-status')).toHaveText('Ready', { timeout: 60_000 })

  // What was drawn from it, and the recording itself.
  await expect(page.getByTestId('drawn-counts')).toBeVisible()
  await expect(page.getByRole('slider', { name: 'Position in the recording' })).toBeVisible()

  // The summary is written after the commit, with what each paragraph rests on.
  await page.getByRole('tab', { name: 'Summary' }).click()
  const summary = page.getByRole('region', { name: 'Summary of the session' })
  await expect(summary.getByText(/^Rests on \d+ statements?$/).first()).toBeVisible({ timeout: 60_000 })
  await expect(summary).toContainText('Written by AI')
  await summary.getByRole('button', { name: 'Bring to therapy: this paragraph' }).first().click()
  await expect(summary.getByRole('button', { name: 'Flagged for therapy: this paragraph' })).toHaveCount(1)

  // The hub lists the flag; homework and an appointment are added by hand.
  await openWay(page, 'Therapy')
  await expect(page.getByRole('list', { name: 'Flagged to bring up' }).getByRole('listitem')).toHaveCount(1)
  await page.getByLabel('Add something to do').fill('An invented thing to try this week')
  await page.getByRole('region', { name: 'Homework' }).getByRole('button', { name: 'Add', exact: true }).click()
  await expect(page.getByRole('list', { name: 'Homework to do' })).toContainText('An invented thing to try this week')
  await page.getByLabel('Add an appointment').fill(inThreeDays())
  await page.getByRole('region', { name: 'Appointments' }).getByRole('button', { name: 'Add', exact: true }).click()
  const coming = page.getByRole('list', { name: 'Coming up' })
  await expect(coming.getByRole('listitem')).toHaveCount(1)

  // The brief is built on opening, from the atlas, the homework and the flag.
  await coming.getByRole('link', { name: 'Brief' }).click()
  const brief = page.getByRole('region', { name: 'The brief' })
  await expect(brief.getByRole('heading', { name: 'Things I wanted to bring up' })).toBeVisible({ timeout: 60_000 })
  await expect(brief.getByRole('heading', { name: 'Homework still open' })).toBeVisible()
  await expect(brief).toContainText('An invented thing to try this week')
  await expect(page.getByRole('button', { name: 'Print or save as PDF' })).toBeVisible()

  // The owner's own version is kept and shown in its place.
  await page.getByRole('button', { name: 'Edit' }).click()
  const editor = page.getByRole('textbox', { name: 'Your brief' })
  await expect(editor).toHaveValue(/Homework still open/)
  await editor.fill('My own invented brief.')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('region', { name: 'Your brief' })).toContainText('My own invented brief.')

  // On a phone nothing scrolls sideways: the brief, the hub, and the session with its player.
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await overflows(page)).toBe(false)
  await page.getByRole('link', { name: 'Back to therapy' }).click()
  await expect(page.getByRole('list', { name: 'Flagged to bring up' }).getByRole('listitem')).toHaveCount(1)
  expect(await overflows(page)).toBe(false)
  await page.getByRole('list', { name: 'Sessions' }).getByRole('link').first().click()
  await expect(page.getByTestId('drawn-counts')).toBeVisible()
  expect(await overflows(page)).toBe(false)
  await page.getByRole('tab', { name: 'Summary' }).click()
  await expect(page.getByRole('region', { name: 'Summary of the session' })).toBeVisible()
  expect(await overflows(page)).toBe(false)
})
