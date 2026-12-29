import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { expect, test, type Page } from '@playwright/test'

import { REVIEW_OFF, TITLE_PREFIX, openAddSource, openAtlas, removeTestSources, setReviewModes, signIn, waitForApi } from './helpers.ts'

const here = path.dirname(fileURLToPath(import.meta.url))
const fixture = JSON.parse(
  readFileSync(path.resolve(here, '../../evals/fixtures/synthetic/journal_one.transcript.json'), 'utf8'),
) as { paragraphs: string[] }
const TITLE = `${TITLE_PREFIX}reviewed journal`

let reviewModes: Awaited<ReturnType<typeof setReviewModes>> | null = null

test.beforeEach(async ({ request }) => {
  await waitForApi(request)
  await removeTestSources(request)
  reviewModes = await setReviewModes(request, { ...REVIEW_OFF, journal: 'always' })
})

test.afterEach(async ({ request }) => {
  await removeTestSources(request)
  if (reviewModes) await setReviewModes(request, reviewModes)
})

/** The map, filtered to this test's source so concepts from other sources do not count. */
async function openMapForThisSource(page: Page) {
  await openAtlas(page)
  const map = page.getByRole('group', { name: 'Your universe' })
  await expect(map.locator('.region')).toHaveCount(6)
  // The atlas is as it was left (D-135): the filters may already be open.
  const filters = page.getByRole('button', { name: /^Filters/ })
  if ((await filters.getAttribute('aria-expanded')) !== 'true') await filters.click()
  await page.getByRole('combobox', { name: 'Source' }).selectOption({ label: TITLE })
  return map
}

// M6R-T10: nothing reaches the map without the owner's commit; rejections stay out, edits go in,
// and a deleted landmark leaves the map, is listed under Deleted, and comes back on restore.
test('review, commit, delete and restore', async ({ page }, testInfo) => {
  await signIn(page)
  await openAddSource(page)
  await page.getByRole('radio', { name: 'Text' }).check()
  await page.getByLabel('Title').fill(TITLE)
  await page.getByRole('textbox', { name: 'Text' }).fill(fixture.paragraphs.join('\n\n'))
  await page.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(page.getByTestId('source-status')).toHaveText('Needs you: review what was found', {
    timeout: 60_000,
  })

  // Not on the map before commit.
  const before = await openMapForThisSource(page)
  await expect(before.getByRole('button', { name: /^Sensation: stomach in knots/ })).toHaveCount(0)

  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: /^Review/ }).click()
  await page.getByRole('link', { name: TITLE }).click()
  await expect(page.getByRole('button', { name: 'Commit to the atlas' })).toBeDisabled()
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.screenshot({ path: testInfo.outputPath('review-1440.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({ path: testInfo.outputPath('review-390.png'), fullPage: true })
  await page.setViewportSize({ width: 1280, height: 800 })

  // One kind of thing at a time (D-169). Reject one concept, with a reason.
  const kinds = page.getByRole('navigation', { name: 'What there is to review' })
  await kinds.getByRole('button', { name: /^Behaviours/ }).click()
  const rejected = page.getByRole('article', { name: 'rewriting the same thing' })
  await rejected.getByRole('button', { name: 'Reject rewriting the same thing' }).click()
  await rejected.getByRole('combobox').selectOption('over_reach')
  await rejected.getByRole('button', { name: 'Confirm rejecting rewriting the same thing' }).click()
  await expect(rejected.getByTestId('verdict')).toHaveText('Rejected · Reads too much into it')

  // Say why in words, and say what was not found (D-179).
  await rejected.getByRole('button', { name: /^Add a note/ }).click()
  await rejected.getByRole('textbox').fill('An invented note.')
  await rejected.getByRole('button', { name: 'Save note' }).click()
  await expect(rejected.getByText('An invented note.')).toBeVisible()
  await page.getByText('Something was missed').click()
  const missed = page.getByRole('form', { name: 'Something was missed' })
  await missed.getByRole('combobox').selectOption('need')
  await missed.getByRole('textbox').fill('An invented gap.')
  await missed.getByRole('button', { name: 'Keep this' }).click()
  await expect(page.getByText('An invented gap.')).toBeVisible()

  // Edit another: a new name.
  await kinds.getByRole('button', { name: /^Sensations/ }).click()
  const edited = page.getByRole('article', { name: 'stomach in knots' })
  await edited.getByRole('button', { name: 'Edit stomach in knots' }).click()
  await edited.getByRole('textbox', { name: 'Name', exact: true }).fill('knotted stomach')
  await edited.getByRole('button', { name: 'Save edit' }).click()
  await expect(page.getByRole('article', { name: 'knotted stomach' }).getByTestId('verdict')).toHaveText(/^Edited/)

  await page.getByRole('button', { name: 'Approve all remaining' }).click()
  await page.getByRole('button', { name: 'Commit to the atlas' }).click()
  await page.goto('/sources')
  await page.getByRole('link', { name: new RegExp(TITLE) }).click()
  await expect(page.getByTestId('source-status')).toHaveText('Ready', { timeout: 60_000 })

  // The report holds the notes, and neither the title nor what was found.
  await page.goto('/review/quality')
  await page.getByRole('button', { name: 'Read the report' }).click()
  const report = page.getByRole('region', { name: 'The report' })
  await expect(report).toContainText('An invented note.')
  await expect(report).toContainText('An invented gap.')
  await expect(report).not.toContainText('rewriting the same thing')
  await expect(report).not.toContainText(TITLE)
  const downloading = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download' }).click()
  expect((await downloading).suggestedFilename()).toBe('review-report.md')

  // The map shows the edit and not the rejected concept.
  const map = await openMapForThisSource(page)
  const landmark = map.getByRole('button', { name: /^Sensation: knotted stomach/ })
  await expect(landmark).toHaveCount(1)
  await expect(map.getByRole('button', { name: /^Sensation: stomach in knots/ })).toHaveCount(0)
  await expect(map.getByRole('button', { name: /^Behaviour: rewriting the same thing/ })).toHaveCount(0)

  // Delete the landmark from its panel.
  await landmark.focus()
  await page.keyboard.press('Enter')
  const panel = page.getByRole('complementary', { name: 'Evidence' })
  await expect(panel.getByRole('heading', { name: 'knotted stomach' })).toBeVisible()
  const controls = panel.getByRole('region', { name: 'Change this' })
  await controls.getByRole('button', { name: 'Delete', exact: true }).click()
  await controls.getByRole('group', { name: 'Delete' }).getByRole('button', { name: 'Delete' }).click()
  await expect(map.getByRole('button', { name: /^Sensation: knotted stomach/ })).toHaveCount(0, { timeout: 20_000 })

  // Listed under Deleted, then restored.
  await page.getByRole('link', { name: 'Deleted', exact: true }).click()
  const item = page.getByRole('listitem').filter({ hasText: 'knotted stomach' })
  await expect(item).toHaveCount(1)
  await page.screenshot({ path: testInfo.outputPath('deleted.png'), fullPage: true })
  await item.getByRole('button', { name: 'Restore knotted stomach' }).click()
  await expect(item).toHaveCount(0, { timeout: 20_000 })

  const after = await openMapForThisSource(page)
  await expect(after.getByRole('button', { name: /^Sensation: knotted stomach/ })).toHaveCount(1)
})

// D-188: what comes from the same place is one rune; it can be taken out again, words can be
// left out of it, and the review is finished without going through what was said.
test('a rune shows what was folded into it, and gives it back', async ({ page }, testInfo) => {
  await signIn(page)
  await openAddSource(page)
  await page.getByRole('radio', { name: 'Text' }).check()
  await page.getByLabel('Title').fill(TITLE)
  await page
    .getByRole('textbox', { name: 'Text' })
    .fill('I kept checking the door tonight. I rewrote one slide eleven times. I rewrote the note to the landlord too.')
  await page.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(page.getByTestId('source-status')).toHaveText('Needs you: review what was found', { timeout: 60_000 })
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: /^Review/ }).click()
  await page.getByRole('link', { name: TITLE }).click()

  const rune = page.getByRole('article', { name: 'making sure' })
  await expect(rune.getByText('Also said as')).toBeVisible()
  await rune.getByRole('button', { name: 'Not this one: I rewrote the note to the landlord too' }).click()
  await expect(rune.getByText('Not in this rune')).toBeVisible()
  await rune.getByRole('button', { name: 'Make its own rune: checking repeatedly' }).click()
  await expect(rune.getByText('Its own rune', { exact: true })).toBeVisible()
  await expect(rune.getByText('Not in this rune')).toBeVisible()
  for (const [name, width] of [['wide', 1280], ['phone', 390]] as const) {
    await page.setViewportSize({ width, height: 844 })
    await page.screenshot({ path: testInfo.outputPath(`folded-${name}.png`), fullPage: true })
  }
  await page.setViewportSize({ width: 1280, height: 800 })

  // The runes are decided, and nobody opened the list of what was said.
  const kinds = page.getByRole('navigation', { name: 'What there is to review' })
  await expect(kinds.getByRole('button', { name: /^Everything that was said/ })).toContainText('optional')
  await page.getByRole('button', { name: 'Commit to the atlas' }).click()
  await page.goto('/sources')
  await page.getByRole('link', { name: new RegExp(TITLE) }).click()
  await expect(page.getByTestId('source-status')).toHaveText('Ready', { timeout: 60_000 })
  const map = await openMapForThisSource(page)
  await expect(map.getByRole('button', { name: /^Behaviour: making sure/ })).toHaveCount(1)
  await expect(map.getByRole('button', { name: /^Behaviour: checking repeatedly/ })).toHaveCount(1)
})
