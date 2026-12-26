import { expect, test } from '@playwright/test'

import {
  ALL_HINTS,
  addPage,
  meetLjos,
  removeTestSources,
  REVIEW_OFF,
  setReviewModes,
  setSettings,
  signIn,
  TITLE_PREFIX,
  waitForApi,
} from './helpers.ts'

// The hints over the atlas, the page that explains it, and what Ljós leans on (D-152, D-153).
let reviewModes: Awaited<ReturnType<typeof setReviewModes>> | null = null

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
  await removeTestSources(request)
  reviewModes = await setReviewModes(request, REVIEW_OFF)
  await addPage(request, `${TITLE_PREFIX}hints`, 'I felt so lonely after the move.')
})

test.afterAll(async ({ request }) => {
  await removeTestSources(request)
  if (reviewModes) await setReviewModes(request, reviewModes)
  await setSettings(request, { hints_seen: ALL_HINTS, companion_framework: 'none' })
})

for (const width of [1440, 390]) {
  test(`one hint at a time, each once, at ${width} px`, async ({ page, request }, info) => {
    await setSettings(request, { hints_seen: ['review', 'constellation'] })
    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 })
    await signIn(page)
    const hint = page.getByRole('complementary', { name: 'A hint' })
    await expect(hint).toContainText('Each light is a rune')
    await page.screenshot({ path: info.outputPath(`hint-${width}.png`) })
    await hint.getByRole('button', { name: 'Got it' }).click()
    await expect(hint).toContainText('This is Ljós')
    // Each "Got it" is saved. The one that matters here holds both.
    const kept = page.waitForResponse(
      (answer) => answer.request().method() === 'PUT' && /"rune".*"ljos"|"ljos".*"rune"/.test(answer.request().postData() ?? ''),
    )
    await hint.getByRole('button', { name: 'Got it' }).click()
    await kept
    await expect(hint).toHaveCount(0)
    // Nothing is shown before the settings are there, so wait for them before saying none is.
    const settings = page.waitForResponse((answer) => answer.url().endsWith('/settings') && answer.request().method() === 'GET')
    await page.reload()
    await settings
    await expect(page.locator('.map-page')).toBeVisible()
    await expect(hint).toHaveCount(0)
  })
}

test('How this works is a page over the atlas, and can bring the hints back', async ({ page }, info) => {
  await signIn(page)
  await page.getByRole('link', { name: 'How this works' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'How this works' })).toBeVisible()
  await expect(page.getByRole('note', { name: 'Legend' }).last()).toBeVisible()
  await page.screenshot({ path: info.outputPath('how.png'), fullPage: true })
  await page.getByRole('button', { name: 'Show the hints again' }).click()
  await expect(page.getByRole('status')).toContainText('back on your atlas')
})

test('what Ljós leans on is chosen in Settings and kept', async ({ page }, info) => {
  await signIn(page)
  await page.goto('/settings')
  const choices = page.getByRole('radiogroup', { name: 'The framework Ljós leans on' })
  await expect(choices.getByRole('radio', { name: /^None/ })).toBeChecked()
  const kept = page.waitForResponse((answer) => answer.request().method() === 'PUT' && answer.ok())
  await choices.getByRole('radio', { name: /^Inner parts/ }).click()
  await kept
  await page.reload()
  await expect(choices.getByRole('radio', { name: /^Inner parts/ })).toBeChecked()
  await choices.scrollIntoViewIfNeeded()
  await page.screenshot({ path: info.outputPath('framework.png') })
})
