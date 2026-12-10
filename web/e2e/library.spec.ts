import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import { EMAIL, PASSWORD, removeTestSources, setReviewModes, signIn, waitForApi } from './helpers.ts'

const TITLE = 'E2E An Invented Book of Stillness'
// The author's words, with a word found nowhere else.
const PASSAGE = 'The quillwort of the mind grows only in still water.'
const NOTE = 'I felt tense reading this. I was worried that I never let anything be still.'
async function session(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  return { 'x-csrf-token': (await login.json()).csrf_token as string }
}

/** Remove every library item and the notes written on their highlights. */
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
  reviewBefore = await setReviewModes(request, { note: 'off' })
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
