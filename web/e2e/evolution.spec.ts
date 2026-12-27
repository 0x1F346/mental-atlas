import { expect, test, type Page } from '@playwright/test'

import {
  addPage,
  asOwner,
  meetLjos,
  openToday,
  removeTestSources,
  REVIEW_OFF,
  setReviewModes,
  signIn,
  TITLE_PREFIX,
  waitForApi,
} from './helpers.ts'

// How the atlas changes over time: something is over (D-145, D-147), a question is
// answered (D-148) and a rune is talked about (D-149). Invented text only.
const BEFORE = `${TITLE_PREFIX}before`
const AFTER = `${TITLE_PREFIX}after`

let reviewModes: Awaited<ReturnType<typeof setReviewModes>> | null = null

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
})

test.beforeEach(async ({ request }) => {
  await removeTestSources(request)
  reviewModes = await setReviewModes(request, REVIEW_OFF)
  await addPage(request, BEFORE, 'I felt so lonely after the move.')
})

test.afterEach(async ({ request }) => {
  await removeTestSources(request)
  if (reviewModes) await setReviewModes(request, reviewModes)
})

/** The card of a rune, opened by its address as a chip under a reply does. */
async function openRune(page: Page, name: string) {
  const id = await asOwner(page.request, async () => {
    const map = (await (await page.request.get('/api/v1/map')).json()) as { landmarks: { id: string; name: string }[] }
    return map.landmarks.find((mark) => mark.name === name)?.id
  })
  expect(id).toBeDefined()
  await signIn(page)
  await page.goto(`/atlas?node=${id}`)
  const card = page.getByRole('complementary', { name: 'Evidence' })
  await expect(card.getByRole('heading', { name })).toBeVisible()
  return card
}

test('what is behind the owner is suggested, approved, and then shown as resolved', async ({ page, request }, info) => {
  await setReviewModes(request, { journal: 'always' })
  await addPage(request, AFTER, 'The loneliness is behind me now. I went for a run this morning.', 'needs_review')
  await signIn(page)
  await page.goto('/review')
  await page.getByRole('link', { name: AFTER }).click()

  const change = page.getByRole('article', { name: 'Mark “loneliness” as resolved' })
  await expect(change).toContainText('You said loneliness is behind you.')
  await page.screenshot({ path: info.outputPath('change-1280.png'), fullPage: true })
  // Approving what is new does not decide it for the owner.
  await page.getByRole('button', { name: 'Approve all that is new' }).click()
  await expect(change.getByTestId('verdict')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Commit to the atlas' })).toBeDisabled()
  await change.getByRole('button', { name: 'Approve Mark “loneliness” as resolved' }).click()
  await expect(change.getByTestId('verdict')).toHaveText('Approved')
  await page.getByRole('button', { name: 'Commit to the atlas' }).click()
  await page.goto('/sources')
  await page.getByRole('link', { name: new RegExp(AFTER) }).click()
  await expect(page.getByTestId('source-status')).toHaveText('Ready', { timeout: 60_000 })

  await page.context().clearCookies()
  await expect(await openRune(page, 'loneliness')).toContainText('Resolved')
})

test('a question about an input is under For today, and its answer is a source of its own', async ({ page, request }) => {
  // The question is written by a job of its own, a moment after the page is in the atlas.
  await asOwner(request, () =>
    expect
      .poll(async () => ((await (await request.get('/api/v1/questions')).json()) as unknown[]).length, { timeout: 30_000 })
      .toBeGreaterThan(0),
  )
  await signIn(page)
  await page.goto('/questions')
  const about = page.getByRole('region', { name: BEFORE })
  await expect(about).toContainText('What was going on around you when loneliness came up?')
  const today = await openToday(page)
  await expect(today.getByRole('link', { name: /question/i })).toHaveAttribute('href', '/questions')
  await page.keyboard.press('Escape')

  await page.goto('/questions')
  await about.getByLabel('Your answer').fill('I felt afraid that nobody would call.')
  await about.getByRole('button', { name: 'Answer', exact: true }).click()
  await expect(about.getByRole('status')).toContainText('Your answer is being read')

  // It is the owner's words that were kept, and the question only stands above them.
  await page.goto('/sources')
  await page.getByRole('link', { name: new RegExp(`Answer about ${BEFORE}`) }).click()
  await expect(page.getByRole('region', { name: 'Transcript' })).toContainText('nobody would call')
  await expect(page.getByRole('region', { name: 'Transcript' })).not.toContainText('What was going on')
  await expect(page.getByText('What was going on around you when loneliness came up?')).toBeVisible()
  await setReviewModes(request, REVIEW_OFF)
})

test('a rune can be asked about from its card, in the window in the corner', async ({ page }, info) => {
  const card = await openRune(page, 'loneliness')
  await card.getByRole('button', { name: 'Ask Ljós about this', exact: true }).click()
  const window = page.getByRole('dialog', { name: 'Conversation with Ljós' })
  const chip = window.getByRole('button', { name: 'Stop asking about loneliness' })
  await expect(chip).toBeVisible()
  await page.screenshot({ path: info.outputPath('ask-1280.png') })
  const sent = page.waitForRequest((asked) => asked.method() === 'POST' && asked.url().endsWith('/turns'))
  await window.getByLabel('Write to Ljós').fill('What do you see in this?')
  await window.getByLabel('Write to Ljós').press('Enter')
  expect((await sent).postDataJSON()).toMatchObject({ about: { kind: 'node' } })
  await expect(window.getByRole('list', { name: 'Conversation' })).toContainText('What do you see in this?')
  await chip.click()
  await expect(chip).toHaveCount(0)
})

test('on a page opened from a card, Ljós keeps his corner and is not over the text', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  const card = await openRune(page, 'loneliness')
  const ljos = page.getByRole('button', { name: 'Talk with Ljós' })
  const left = async () => (await ljos.boundingBox())?.x ?? 0
  const beside = await left()
  await card.getByRole('link', { name: 'Open in transcript' }).first().click()
  await expect(page).toHaveURL(/\/sources\//)
  await expect.poll(left).toBeGreaterThan(beside + 200)
  const text = await page.locator('.over .transcript').boundingBox()
  expect(text).not.toBeNull()
  await expect.poll(left).toBeGreaterThanOrEqual((text?.x ?? 0) + (text?.width ?? 0))
})
