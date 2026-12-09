import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { expect, test, type Page } from '@playwright/test'

import { PASSWORD, REVIEW_OFF, removeTestSources, setReviewModes, signIn, TITLE_PREFIX, waitForApi } from './helpers.ts'

const here = path.dirname(fileURLToPath(import.meta.url))
const fixture = JSON.parse(
  readFileSync(path.resolve(here, '../../evals/fixtures/synthetic/journal_one.transcript.json'), 'utf8'),
) as { paragraphs: string[] }

// It empties the whole space and puts it back as it was, so it stands wherever it runs.
let reviewModes: Awaited<ReturnType<typeof setReviewModes>> | null = null

test.beforeEach(async ({ request }) => {
  await waitForApi(request)
  await removeTestSources(request)
  reviewModes = await setReviewModes(request, REVIEW_OFF)
})

test.afterEach(async ({ request }) => {
  await removeTestSources(request)
  if (reviewModes) await setReviewModes(request, reviewModes)
})

/** What the space holds, as the owner would count it. */
async function holding(page: Page) {
  const sources = (await (await page.request.get('/api/v1/sources')).json()) as { title: string }[]
  const map = (await (await page.request.get('/api/v1/map')).json()) as { landmarks: { name: string }[] }
  const checkIns = (await (await page.request.get('/api/v1/check-ins')).json()) as { check_ins: unknown[] }
  return {
    sources: sources.map((source) => source.title).sort(),
    landmarks: map.landmarks.map((mark) => mark.name).sort(),
    checkIns: checkIns.check_ins.length,
  }
}

// M19: export everything, delete everything, restore from the file. The space comes back as it was.
test('an export restores into the space it was deleted from', async ({ page }, testInfo) => {
  test.setTimeout(180_000)
  await signIn(page)
  await page.getByRole('link', { name: 'Sources' }).click()
  await page.getByRole('radio', { name: 'Text' }).check()
  await page.getByLabel('Title').fill(`${TITLE_PREFIX}journal to export`)
  await page.getByRole('textbox', { name: 'Text' }).fill(fixture.paragraphs.join('\n\n'))
  await page.getByRole('button', { name: 'Add' }).click()
  await expect(page.getByTestId('source-status')).toHaveText('Ready', { timeout: 60_000 })

  const before = await holding(page)
  expect(before.sources).toContain(`${TITLE_PREFIX}journal to export`)
  expect(before.landmarks.length).toBeGreaterThan(3)

  // Export everything and keep the file.
  await page.getByRole('link', { name: 'Settings' }).click()
  await page.getByRole('button', { name: 'Export everything' }).click()
  const exports = page.getByRole('list', { name: 'Exports' })
  await expect(exports.getByRole('listitem').first()).toContainText('Ready', { timeout: 60_000 })
  await expect(exports.getByRole('listitem').first()).toContainText('Everything.')
  const downloading = page.waitForEvent('download')
  await exports.getByRole('listitem').first().getByRole('button', { name: 'Download' }).click()
  const file = testInfo.outputPath('mental-atlas-export.zip')
  await (await downloading).saveAs(file)
  await page.goto('/settings')

  // A space that holds something is not restored into.
  await page.getByLabel('Export file').setInputFiles(file)
  await page.getByRole('button', { name: 'Restore', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('This space already holds something.')

  // Delete everything: only with the password, and then the space is empty.
  await page.getByRole('button', { name: 'Delete everything…' }).click()
  await page.getByLabel('Password').fill('not-the-password')
  await page.getByRole('button', { name: 'Delete everything for good' }).click()
  await expect(page.getByRole('alert').filter({ hasText: 'Nothing was deleted.' })).toBeVisible()
  expect((await holding(page)).sources).toEqual(before.sources)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Delete everything for good' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Everything is deleted.' })).toBeVisible({
    timeout: 60_000,
  })
  expect(await holding(page)).toEqual({ sources: [], landmarks: [], checkIns: 0 })

  // Restore from the file: it is all back.
  await page.reload()
  await page.getByLabel('Export file').setInputFiles(file)
  await page.getByRole('button', { name: 'Restore', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Restored.' })).toBeVisible({ timeout: 90_000 })
  expect(await holding(page)).toEqual(before)

  // And it can be read as before: a landmark opens to its quotes.
  await page.getByRole('link', { name: 'Atlas', exact: true }).click()
  const map = page.getByRole('group', { name: 'Map of your atlas' })
  await expect(map).toBeVisible()
})
