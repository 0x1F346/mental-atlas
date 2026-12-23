import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import { EMAIL, PASSWORD, removeTestSources, setReviewModes, signIn, TITLE_PREFIX, waitForApi } from './helpers.ts'

const TITLE = 'E2E An Invented Book of Stillness'
// The author's words, with a word found nowhere else.
const PASSAGE = 'The quillwort of the mind grows only in still water.'
const NOTE = 'I felt tense reading this. I was worried that I never let anything be still.'
// A journal entry, so the atlas has something for a suggestion to rest on.
const ENTRY = 'I felt tense in my chest before the meeting. I was worried about saying the wrong thing. Afterwards I felt relieved.'

async function session(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  return { 'x-csrf-token': (await login.json()).csrf_token as string }
}

/** Remove every library item and the notes written on their highlights, and answer every waiting suggestion. */
async function emptyLibrary(request: APIRequestContext) {
  const headers = await session(request)
  const listed = (await (await request.get('/api/v1/library')).json()) as { items: { id: string }[] }
  for (const row of listed.items) {
    const full = (await (await request.get(`/api/v1/library/${row.id}`)).json()) as { highlights: { note_source_id: string | null }[] }
    for (const highlight of full.highlights) {
      if (highlight.note_source_id) await request.delete(`/api/v1/sources/${highlight.note_source_id}`, { headers })
    }
    await request.delete(`/api/v1/library/${row.id}`, { headers })
  }
  const waiting = (await (await request.get('/api/v1/recommendations')).json()) as { recommendations: { id: string }[] }
  for (const row of waiting.recommendations) {
    await request.post(`/api/v1/recommendations/${row.id}`, { headers, data: { action: 'dismiss' } })
  }
  await request.post('/api/v1/auth/logout', { headers })
}

async function somethingInTheAtlas(request: APIRequestContext) {
  const headers = await session(request)
  const made = await request.post('/api/v1/sources', {
    headers,
    data: { kind: 'journal', title: `${TITLE_PREFIX}library day`, occurred_at: new Date().toISOString(), text: ENTRY },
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
  await emptyLibrary(request)
  reviewBefore = await setReviewModes(request, { journal: 'off', note: 'off' })
})

test.afterEach(async ({ request }) => {
  await emptyLibrary(request)
  await removeTestSources(request)
  await setReviewModes(request, reviewBefore)
})

test('a highlight is kept, and only the owner’s note on it reaches the atlas', async ({ page }) => {
  await signIn(page)
  await page.getByRole('link', { name: 'Library' }).click()
  await expect(page.getByRole('heading', { name: 'Library', level: 1 })).toBeVisible()
  await page.getByLabel('Title').fill(TITLE)
  await page.getByLabel('By', { exact: true }).fill('A. N. Author')
  await page.getByRole('button', { name: 'Add to my library' }).click()
  const mine = page.getByRole('list', { name: 'Your library' })
  await expect(mine).toContainText(TITLE)
  expect(await overflows(page)).toBe(false)

  await mine.getByRole('button', { name: 'Add a highlight' }).click()
  await page.getByLabel(/A passage, in the author/).fill(PASSAGE)
  await page.getByLabel(/Where it is/).fill('p. 41')
  await page.getByLabel(/What it made you think/).fill(NOTE)
  await page.getByRole('button', { name: 'Keep this highlight' }).click()
  const kept = page.getByRole('list', { name: `Highlights from ${TITLE}` })
  await expect(kept).toContainText(PASSAGE)
  await expect(kept.getByRole('link', { name: 'Your note on it' })).toBeVisible()
  expect(await overflows(page)).toBe(false)

  // The note is a source of its own, it goes through the pipeline, and it holds none of the passage.
  let noteId = ''
  await expect
    .poll(
      async () => {
        const sources = (await (await page.request.get('/api/v1/sources')).json()) as { id: string; title: string; status: string }[]
        const note = sources.find((source) => source.title === 'Library note')
        noteId = note?.id ?? ''
        return note?.status
      },
      { timeout: 60_000 },
    )
    .toBe('ready')
  await page.goto(`/sources/${noteId}`)
  await expect(page.getByText(/I felt tense reading this/).first()).toBeVisible()
  await expect(page.getByText(/quillwort/)).toHaveCount(0)
})

// M27's exit condition: a recommendation shows the atlas items behind it.
test('a suggestion shows the atlas items behind it and is saved to the library', async ({ page, request }) => {
  await somethingInTheAtlas(request)
  await signIn(page)
  await page.goto('/library')
  await page.getByRole('button', { name: 'Suggest some' }).click()
  const suggestions = page.getByRole('list', { name: 'Suggestions' })
  await expect(suggestions).toBeVisible({ timeout: 30_000 })
  const first = suggestions.getByRole('listitem').first()
  await expect(first).toContainText('Suggested because of:')
  await expect(first.getByRole('list').getByRole('link').first()).toBeVisible()
  expect(await overflows(page)).toBe(false)
  const title = (await first.locator('.med-name').textContent()) ?? ''
  expect(title).not.toBe('')
  await first.getByRole('button', { name: /^Save / }).click()
  await expect(page.getByRole('list', { name: 'Your library' })).toContainText(title)
})
