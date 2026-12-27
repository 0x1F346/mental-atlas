import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import {
  EMAIL,
  meetLjos,
  PASSWORD,
  removeTestSources,
  REVIEW_OFF,
  setReviewModes,
  signIn,
  TITLE_PREFIX,
  waitForApi,
} from './helpers.ts'

const here = path.dirname(fileURLToPath(import.meta.url))
const fixture = JSON.parse(
  readFileSync(path.resolve(here, '../../evals/fixtures/synthetic/journal_one.transcript.json'), 'utf8'),
) as { paragraphs: string[] }
/** Named so that `removeTestSources` finds it. */
const RECORDED = `${TITLE_PREFIX}recorded session`
const ENTRY = fixture.paragraphs.join('\n\n')
// A one-pixel picture: the fake reader finds the same invented lines on any page.
const PICTURE = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64',
)

// The recorder is given the browser's invented microphone: no prompt and no real sound.
test.use({
  permissions: ['microphone'],
  launchOptions: { args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] },
})

/** Take the journal back to empty: sent entries go with their sources, drafts are discarded. */
async function emptyJournal(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  const journal = (await (await request.get('/api/v1/journal')).json()) as {
    entries: { id: string; source_id: string | null }[]
  }
  for (const entry of journal.entries) {
    const url = entry.source_id ? `/api/v1/sources/${entry.source_id}` : `/api/v1/journal/${entry.id}`
    await request.delete(url, { headers })
  }
  await request.post('/api/v1/auth/logout', { headers })
}

// The done-when is that each way in produces a source that reaches the map. Review is
// switched off here so that it does so without the review window, which has its own specs.
let reviewModes: Awaited<ReturnType<typeof setReviewModes>> | null = null

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
})

test.beforeEach(async ({ request }) => {
  await emptyJournal(request)
  reviewModes = await setReviewModes(request, REVIEW_OFF)
})

test.afterEach(async ({ request }) => {
  await emptyJournal(request)
  await removeTestSources(request)
  if (reviewModes) await setReviewModes(request, reviewModes)
})

async function inTheAtlas(page: Page) {
  await expect(page.getByRole('status').filter({ hasText: 'In the atlas' })).toBeVisible({ timeout: 60_000 })
}

async function onTheMap(page: Page, landmark: RegExp) {
  await page.goto('/atlas')
  const map = page.getByRole('group', { name: 'Your universe' })
  await expect(map.getByRole('button', { name: landmark })).toBeVisible()
}

/** Drop a file on an element, as a drag from the desktop would. */
async function dropFile(page: Page, selector: string, name: string, type: string, text: string) {
  // Run as text in the page: the specs are compiled without the browser's own types.
  const file = JSON.stringify({ name, type, text })
  const dataTransfer = await page.evaluateHandle(`(() => {
    const file = ${file}
    const transfer = new DataTransfer()
    transfer.items.add(new File([file.text], file.name, { type: file.type }))
    return transfer
  })()`)
  await page.dispatchEvent(selector, 'dragenter', { dataTransfer })
  await page.dispatchEvent(selector, 'drop', { dataTransfer })
}

test('written on a phone: saved as it is typed, and on the map once done', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await signIn(page)
  await page.goto('/journal')
  await page.getByRole('button', { name: 'Write', exact: true }).click()
  await page.getByLabel('Your entry').fill(ENTRY)
  await expect(page.getByText('Saved', { exact: true })).toBeVisible()

  // Leaving and coming back finds the draft as it was left.
  await page.goto('/journal')
  await page.getByRole('region', { name: 'Drafts' }).getByRole('link').click()
  await expect(page.getByLabel('Your entry')).toHaveValue(ENTRY)
  await page.screenshot({ path: testInfo.outputPath('journal-editor-phone.png') })

  await page.getByRole('button', { name: 'Done' }).click()
  await inTheAtlas(page)
  await onTheMap(page, /^Sensation: stomach in knots/)
})

test('guided: his prompt is shown beside the entry and is not part of it', async ({ page }) => {
  await signIn(page)
  await page.goto('/journal')
  const offered = page.getByRole('region', { name: 'A prompt from Ljós' })
  const prompt = (await offered.locator('.journal-prompt-text').innerText()).trim()
  expect(prompt.length).toBeGreaterThan(10)
  await offered.getByRole('button', { name: 'Write from this' }).click()
  await expect(page.getByText('Ljós asked')).toBeVisible()
  await expect(page.getByText(prompt)).toBeVisible()
  await page.getByLabel('Your entry').fill(ENTRY)
  await page.getByRole('button', { name: 'Done' }).click()
  await inTheAtlas(page)

  // The source holds the owner's four paragraphs and nothing of his.
  await page.getByRole('link', { name: 'Open in Sources' }).click()
  const transcript = page.getByRole('region', { name: 'Transcript' })
  await expect(transcript.getByRole('listitem')).toHaveCount(fixture.paragraphs.length)
  await expect(transcript).not.toContainText(prompt)
  await onTheMap(page, /^Sensation: stomach in knots/)
})

test('spoken: recorded here, kept, and through the voice note path to the map', async ({ page }) => {
  await signIn(page)
  await page.goto('/journal')
  await page.getByRole('button', { name: 'Speak' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Recording' })).toBeVisible()
  await page.waitForTimeout(1500)
  await page.getByRole('button', { name: 'Stop' }).click()
  await expect(page.getByLabel('Your recording')).toBeVisible()
  await expect(page.getByText('Nothing has left this device yet.')).toBeVisible()
  await page.getByRole('button', { name: 'Keep it' }).click()

  await inTheAtlas(page)
  await expect(page.getByText('Spoken', { exact: false }).first()).toBeVisible()
  await page.getByRole('link', { name: 'Open in Sources' }).click()
  await expect(page.getByTestId('source-status')).toHaveText('Ready')
  await onTheMap(page, /^Feeling: dread/)
})

test('a therapy session recorded in the app goes on while other pages are open, and becomes a session', async ({ page }, testInfo) => {
  await signIn(page)
  await page.goto('/record')
  await page.getByRole('radio', { name: /Therapy session/ }).check()
  const start = page.getByRole('button', { name: 'Start recording' })
  await expect(start).toBeDisabled()
  await page.getByRole('checkbox', { name: 'My therapist has agreed' }).check()
  await page.screenshot({ path: testInfo.outputPath('record.png') })
  await start.click()
  await expect(page.getByRole('status').filter({ hasText: 'Recording' })).toBeVisible()
  await page.getByRole('button', { name: 'Return to your atlas' }).click()
  await page.getByRole('link', { name: /^Recording \d/ }).click()
  await page.waitForTimeout(1000)
  await page.getByRole('button', { name: 'Stop' }).click()
  await page.getByLabel('Name').fill(RECORDED)
  await page.getByRole('button', { name: 'Keep it' }).click()
  await expect(page).toHaveURL(/\/sources\/[0-9a-f-]{36}$/)
  await expect(page.getByRole('heading', { name: RECORDED })).toBeVisible()
})

test('a photographed page: read, checked against the picture, then on the map', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await signIn(page)
  await page.goto('/journal')
  await page
    .getByLabel('A file to add')
    .setInputFiles({ name: 'page.png', mimeType: 'image/png', buffer: PICTURE })

  // Nothing is sent before the owner has seen what was read.
  const text = page.getByLabel('Your entry')
  await expect(text).toHaveValue(/I felt a lot of dread before the review/, { timeout: 60_000 })
  await expect(page.getByAltText('The page you photographed')).toBeVisible()
  await expect(page.getByText(/Check it against the picture/)).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('journal-page-check-phone.png') })

  // The owner corrects a word, and that is what the source holds.
  await text.fill((await text.inputValue()).replace('Monday', 'Tuesday'))
  await expect(page.getByText('Saved', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Done' }).click()
  await inTheAtlas(page)
  await expect(page.getByAltText('The page you photographed')).toBeVisible()
  await page.getByRole('link', { name: 'Open in Sources' }).click()
  await expect(page.getByRole('region', { name: 'Transcript' })).toContainText('with Dana on Tuesday')
  await onTheMap(page, /^Feeling: dread/)
})

test('a dropped text file becomes a draft to look over, and reaches the map', async ({ page }) => {
  await signIn(page)
  await page.goto('/journal')
  await expect(page.getByRole('button', { name: 'Write', exact: true })).toBeVisible()
  await dropFile(page, 'main.journal-page', 'an invented evening.txt', 'text/plain', ENTRY)
  await expect(page.getByLabel('Your entry')).toHaveValue(ENTRY)
  await expect(page.getByLabel('Title (optional)')).toHaveValue('an invented evening')
  await page.getByRole('button', { name: 'Done' }).click()
  await inTheAtlas(page)
  await onTheMap(page, /^Sensation: stomach in knots/)
})

test('adding a source takes a dropped file', async ({ page }) => {
  await signIn(page)
  await page.goto('/sources/new')
  await dropFile(page, 'form[aria-label="Add a source"]', 'E2E dropped page.txt', 'text/plain', ENTRY)
  await expect(page.getByRole('radio', { name: 'Text' })).toBeChecked()
  await expect(page.getByRole('textbox', { name: 'Text' })).toHaveValue(ENTRY)
  await expect(page.getByLabel('Title')).toHaveValue('E2E dropped page')
})
