import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import { EMAIL, PASSWORD, removeTestSources, setReviewModes, signIn, TITLE_PREFIX, waitForApi } from './helpers.ts'

const NOTE = 'My shoulders came down. I felt calmer afterwards, and a bit tired.'
// A journal entry of today, so the atlas has something from this week to write around.
const ENTRY = 'I felt tense in my chest before the meeting. I was worried about saying the wrong thing. Afterwards I felt relieved.'

async function session(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  return { 'x-csrf-token': (await login.json()).csrf_token as string }
}

/** Remove every practice that is not built in; its sessions go with it. */
async function emptyPractices(request: APIRequestContext) {
  const headers = await session(request)
  const listed = (await (await request.get('/api/v1/practices')).json()) as { practices: { id: string; origin: string }[] }
  for (const row of listed.practices.filter((one) => one.origin !== 'built_in')) {
    await request.delete(`/api/v1/practices/${row.id}`, { headers })
  }
  await request.post('/api/v1/auth/logout', { headers })
}

/** Write a journal entry dated now and wait until the atlas has it. */
async function somethingThisWeek(request: APIRequestContext) {
  const headers = await session(request)
  const made = await request.post('/api/v1/sources', {
    headers,
    data: { kind: 'journal', title: `${TITLE_PREFIX}practice day`, occurred_at: new Date().toISOString(), text: ENTRY },
  })
  expect(made.ok()).toBeTruthy()
  const id = ((await made.json()) as { source: { id: string } }).source.id
  await expect
    .poll(async () => ((await (await request.get(`/api/v1/sources/${id}`)).json()) as { status: string }).status, { timeout: 60_000 })
    .toBe('ready')
  await request.post('/api/v1/auth/logout', { headers })
}

function overflows(page: Page): Promise<boolean> {
  return page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)
}

let reviewBefore: Record<string, 'always' | 'off'> = {}

test.use({ viewport: { width: 390, height: 844 } })

test.beforeEach(async ({ request }) => {
  await waitForApi(request)
  await removeTestSources(request)
  await emptyPractices(request)
  // The journal entry and the note go straight to the atlas, with nothing to review.
  reviewBefore = await setReviewModes(request, { journal: 'off', note: 'off' })
})

test.afterEach(async ({ request }) => {
  await emptyPractices(request)
  await removeTestSources(request)
  await setReviewModes(request, reviewBefore)
})

test('a generated practice is read, kept and run, and its note reaches the atlas', async ({ page, request }) => {
  await somethingThisWeek(request)
  await signIn(page)
  await page.getByRole('link', { name: 'Practices' }).click()
  await expect(page.getByRole('heading', { name: 'Practices', level: 1 })).toBeVisible()
  await expect(page.getByRole('list', { name: 'Your practices' })).toContainText('Slow breathing')

  // Asked for, it comes as a draft and is not among the practices yet.
  await page.getByRole('button', { name: 'Write one from my atlas' }).click()
  const drafts = page.getByRole('list', { name: 'Drafts to read' })
  await expect(drafts).toContainText('A few slow breaths', { timeout: 30_000 })
  await expect(drafts).toContainText('Written around:')
  await expect(page.getByRole('list', { name: 'Your practices' })).not.toContainText('A few slow breaths')

  // Read, and kept.
  await drafts.getByRole('button', { name: /Keep it/ }).click()
  const mine = page.getByRole('list', { name: 'Your practices' })
  await expect(mine).toContainText('A few slow breaths')
  await expect(mine).toContainText('Written from your atlas')
  expect(await overflows(page)).toBe(false)

  // Run: begin, the words and the timer, done, a note.
  await mine.getByRole('button', { name: /Begin\s*A few slow breaths/ }).click()
  await page.getByRole('button', { name: 'Begin', exact: true }).click()
  await expect(page.getByRole('list', { name: 'The practice' })).toContainText('You can stop at any point.')
  await expect(page.getByRole('timer')).toContainText('of about 4 minutes')
  expect(await overflows(page)).toBe(false)
  await page.getByRole('button', { name: 'I’m done' }).click()
  await page.getByLabel(/A few words about it/).fill(NOTE)
  await page.getByRole('button', { name: 'Save and close' }).click()
  await expect(page.getByRole('list', { name: 'Your practices' })).toBeVisible()

  // The note is a source of its own, and the pipeline takes it to the atlas.
  await page.goto('/sources')
  const row = page.getByRole('link', { name: /Practice note/ }).first()
  await expect(row).toBeVisible()
  await expect
    .poll(
      async () => {
        const sources = (await (await page.request.get('/api/v1/sources')).json()) as { kind: string; status: string }[]
        return sources.find((source) => source.kind === 'note')?.status
      },
      { timeout: 60_000 },
    )
    .toBe('ready')

  // And the session is on the timeline, by the practice's name.
  await page.goto('/atlas/timeline')
  await expect(page.locator('li[data-kind="practice_session"]').first()).toContainText('A few slow breaths')
})
