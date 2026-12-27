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
  test(`home is the atlas, with Ljós in its corner and one way to add, at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 })
    await signIn(page)

    // The atlas is home (D-130): nothing scrolls sideways and the top bar stays short,
    // one row on a desk and two on a phone.
    await expect(page).toHaveURL(/\/atlas$/)
    await expect(page.locator('.map-page')).toBeVisible()
    expect(await overflows(page)).toBe(false)
    const bar = await page.locator('.topbar').boundingBox()
    expect(bar?.height ?? 999).toBeLessThan(width === 390 ? 100 : 72)

    // One button holds every way to add to it.
    await page.getByRole('button', { name: 'Add to your atlas' }).click()
    const sheet = page.getByRole('dialog', { name: 'Add to your atlas' })
    await expect(sheet.getByRole('link')).toHaveCount(6)
    await expect(sheet.getByText('What would you like to add?')).toBeVisible()
    expect(await overflows(page)).toBe(false)
    // Escape puts it away and leaves the atlas as it was.
    await page.keyboard.press('Escape')
    await expect(sheet).toHaveCount(0)
    await page.getByRole('button', { name: 'Add to your atlas' }).click()
    // Where the atlas is looking, by where a part of life is drawn on the screen.
    const family = page.locator('.map-frame button.region[data-area="family"]')
    await expect.poll(async () => (await family.boundingBox())?.width ?? 0).toBeGreaterThan(0)
    const before = await family.boundingBox()
    await sheet.getByRole('link', { name: /^Sources/ }).click()
    await expect(page).toHaveURL(/\/sources$/)
    await expect(page.getByRole('heading', { name: 'Sources', level: 1 })).toBeVisible()
    expect(await overflows(page)).toBe(false)

    // The page lies over the atlas (D-135): the atlas is still there, has not moved, and
    // is out of reach. Only the page over it is a page to a reader.
    await expect(page.locator('.map-page')).toHaveAttribute('inert', '')
    await expect(page.getByRole('main')).toHaveCount(1)
    expect(await family.boundingBox()).toEqual(before)
    // The cross is in the corner of the page itself. A page chosen from the sheet that adds
    // goes back to the sheet, and from there to the atlas, as it was left (D-170).
    const back = page.getByRole('button', { name: 'Back to what you can add' })
    const corner = await back.boundingBox()
    const paper = await page.locator('.over > main').boundingBox()
    const right = (paper?.x ?? 0) + (paper?.width ?? 0)
    expect((corner?.x ?? 0) + (corner?.width ?? 0)).toBeLessThan(right)
    expect((corner?.x ?? 0) + (corner?.width ?? 0)).toBeGreaterThan(right - 40)
    await back.click()
    await expect(sheet).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(sheet).toHaveCount(0)
    const cross = page.getByRole('button', { name: 'Return to your atlas' })
    await expect(page).toHaveURL(/\/atlas$/)
    await expect(page.locator('.map-page')).not.toHaveAttribute('inert', '')
    await expect(cross).toHaveCount(0)
    expect(await family.boundingBox()).toEqual(before)
    // Escape does the same.
    await page.goto('/sources')
    await expect(page.getByRole('heading', { name: 'Sources', level: 1 })).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(page).toHaveURL(/\/atlas$/)
    await page.goto('/sources')

    // Ljós is in the corner of every page, and the conversation opens over it.
    const ljos = page.getByRole('button', { name: 'Talk with Ljós' })
    const box = await ljos.boundingBox()
    expect((box?.x ?? 0) + (box?.width ?? 0)).toBeGreaterThan(width - 130)
    expect((box?.y ?? 0) + (box?.height ?? 0)).toBeGreaterThan((page.viewportSize()?.height ?? 0) - 40)
    await ljos.click()
    const pane = page.getByRole('dialog', { name: 'Conversation with Ljós' })
    await expect(pane.getByLabel('Write to Ljós')).toBeVisible()
    await expect(page).toHaveURL(/\/sources$/)
    // The words have a ground of their own: the window is not see-through.
    await expect(pane).toHaveCSS('background-color', /^rgb\(/)
    expect(await overflows(page)).toBe(false)
    await pane.getByRole('button', { name: 'Put the conversation away' }).click()
    await expect(pane).toHaveCount(0)

    // The keyboard reaches him too, and the name in the top bar leads home.
    await page.keyboard.press('Alt+KeyL')
    await expect(pane).toBeVisible()
    await page.keyboard.press('Alt+KeyL')
    await expect(pane).toHaveCount(0)
    await page.getByRole('link', { name: 'Mental Atlas' }).click()
    await expect(page).toHaveURL(/\/atlas$/)
  })
}
