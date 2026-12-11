import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import { EMAIL, PASSWORD, removeTestSources, setReviewModes, signIn, waitForApi } from './helpers.ts'

const TITLE = 'E2E phone in the kitchen'
const NOTE = 'I slept a little longer most nights. I felt calmer in the mornings.'
const DAY = 86_400_000

async function session(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  return { 'x-csrf-token': (await login.json()).csrf_token as string }
}

/** Remove every experiment, and the note written at the end of each. */
async function emptyExperiments(request: APIRequestContext) {
  const headers = await session(request)
  const listed = (await (await request.get('/api/v1/experiments')).json()) as {
    experiments: { id: string; outcome_source_id: string | null }[]
  }
  for (const row of listed.experiments) {
    await request.delete(`/api/v1/experiments/${row.id}`, { headers })
    if (row.outcome_source_id) await request.delete(`/api/v1/sources/${row.outcome_source_id}`, { headers })
  }
  await request.post('/api/v1/auth/logout', { headers })
}

/** Invented check-ins on some of the last four weeks' days. */
async function someCheckIns(request: APIRequestContext) {
  const headers = await session(request)
  for (const [daysAgo, mood] of [
    [25, 2],
    [18, 3],
    [11, 3],
    [4, 4],
  ] as const) {
    const at = new Date(Date.now() - daysAgo * DAY).toISOString()
    const made = await request.post('/api/v1/check-ins', { data: { at, mood, energy: 3 }, headers })
    expect(made.ok()).toBeTruthy()
  }
  await request.post('/api/v1/auth/logout', { headers })
}

function dateInput(at: Date): string {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}`
}

function overflows(page: Page): Promise<boolean> {
  return page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)
}

let reviewBefore: Record<string, 'always' | 'off'> = {}

test.use({ viewport: { width: 390, height: 844 } })

test.beforeEach(async ({ request }) => {
  await waitForApi(request)
  await removeTestSources(request)
  await emptyExperiments(request)
  // The note goes straight to the atlas, with nothing to review.
  reviewBefore = await setReviewModes(request, { note: 'off' })
})

test.afterEach(async ({ request }) => {
  await emptyExperiments(request)
  await setReviewModes(request, reviewBefore)
})

// M26's exit condition: an invented four-week experiment closes with a chart and a note.
test('a four-week experiment closes with a chart and a note', async ({ page, request }) => {
  await someCheckIns(request)
  await signIn(page)
  await page.getByRole('link', { name: 'Experiments' }).click()
  await expect(page.getByRole('heading', { name: 'Experiments', level: 1 })).toBeVisible()
  expect(await overflows(page)).toBe(false)

  // Four weeks that ended yesterday.
  await page.getByLabel('What you are trying').fill(TITLE)
  await page.getByLabel('What you want to find out').fill('Do the mornings feel different?')
  await page.getByLabel('Something to watch').selectOption({ label: 'Mood (1 to 5)' })
  await page.getByLabel('First day').fill(dateInput(new Date(Date.now() - 28 * DAY)))
  await page.getByLabel('Last day').fill(dateInput(new Date(Date.now() - DAY)))
  await page.getByRole('button', { name: 'Start the experiment' }).click()

  await expect(page.getByRole('heading', { name: TITLE, level: 1 })).toBeVisible()
  await expect(page.getByText(/Its last day has passed/)).toBeVisible()
  // The chart: mood over the experiment's days.
  await expect(page.getByRole('heading', { name: /Mood/, level: 2 })).toBeVisible()
  await expect(page.getByRole('img', { name: /Mood from/ })).toBeVisible()
  expect(await overflows(page)).toBe(false)

  // It asks how it went, and the answer closes it.
  await expect(page.getByRole('heading', { name: 'How did it go?' })).toBeVisible()
  await page.getByLabel(/In your own words/).fill(NOTE)
  await page.getByRole('button', { name: 'Close with this note' }).click()
  await expect(page.getByText(/^Closed/)).toBeVisible()
  await expect(page.getByRole('link', { name: 'Read your note' })).toBeVisible()
  await expect(page.getByRole('img', { name: /Mood from/ })).toBeVisible()

  // The note is a source of its own, and the pipeline takes it to the atlas.
  await expect
    .poll(
      async () => {
        const sources = (await (await page.request.get('/api/v1/sources')).json()) as { title: string; status: string }[]
        return sources.find((source) => source.title === 'Experiment note')?.status
      },
      { timeout: 60_000 },
    )
    .toBe('ready')

  // And the experiment is on the timeline, by its name.
  await page.goto('/atlas/timeline')
  await expect(page.locator('li[data-kind="experiment"]').first()).toContainText(TITLE)
})
