import { expect, test, type Page } from '@playwright/test'

import { meetLjos, signIn, waitForApi } from './helpers.ts'

/** Whether the page is wider than its window, which would mean sideways scrolling. */
async function overflows(page: Page): Promise<boolean> {
  return page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)
}

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
})

for (const width of [1440, 390]) {
  test(`home shows Ljós and leads to the tools at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 })
    await signIn(page)

    // Home is Ljós, a greeting and the capture button; nothing scrolls sideways.
    const ljos = page.getByRole('img', { name: /^Ljós, / })
    await expect(ljos).toBeVisible()
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    const box = await ljos.boundingBox()
    const middle = box ? box.x + box.width / 2 : Number.NaN
    expect(Math.abs(middle - width / 2)).toBeLessThan(8)
    expect(await overflows(page)).toBe(false)

    // The map lives at /atlas now.
    await page.getByRole('link', { name: 'Atlas', exact: true }).click()
    await expect(page).toHaveURL(/\/atlas$/)
    await expect(page.locator('.map-page')).toBeVisible()
    expect(await overflows(page)).toBe(false)

    // Inside a tool Ljós sits in the corner, one click from the conversation.
    await page.getByRole('link', { name: 'Talk with Ljós', exact: true }).click()
    await expect(page).toHaveURL(/\/talk$/)
    await expect(page.getByLabel('Write to Ljós')).toBeVisible()
    expect(await overflows(page)).toBe(false)
    await page.getByRole('link', { name: 'Mental Atlas' }).click()
    await expect(page).toHaveURL(/\/$/)

    // The capture button leads to where a source is added.
    await page.getByRole('link', { name: /Capture something/ }).click()
    await expect(page).toHaveURL(/\/sources$/)
    await expect(page.getByRole('heading', { name: 'Sources', level: 1 })).toBeVisible()
    expect(await overflows(page)).toBe(false)

    // And the keyboard reaches him too.
    await page.keyboard.press('Alt+KeyL')
    await expect(page).toHaveURL(/\/talk$/)
  })
}
