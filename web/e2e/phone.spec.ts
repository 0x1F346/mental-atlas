import { expect, test, type CDPSession, type Page } from '@playwright/test'

import { meetLjos, signIn, waitForApi } from './helpers.ts'

// The app on a phone (D-182), with a finger and not a mouse.
test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
})

const overflows = (page: Page) => page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)

/** A finger that is put down, moved and lifted. */
async function pull(page: Page, finger: CDPSession, from: [number, number], by: [number, number]) {
  const at = (step: number) => [{ x: from[0] + (by[0] * step) / 8, y: from[1] + (by[1] * step) / 8 }]
  await finger.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: at(0) })
  for (let step = 1; step <= 8; step++) {
    await finger.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: at(step) })
    await page.waitForTimeout(16)
  }
  await finger.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
}

test('the atlas fills the screen, and everything else is behind five tabs at its foot', async ({ page }) => {
  await signIn(page)
  await expect(page).toHaveURL(/\/atlas$/)
  expect(await overflows(page)).toBe(false)
  const tabs = page.getByRole('navigation', { name: 'Main' })
  const foot = await tabs.boundingBox()
  expect((foot?.y ?? 0) + (foot?.height ?? 0)).toBe(844)
  // Each is as large as a finger, and Ljós is in the middle.
  for (const tab of await tabs.locator('.tab').all()) {
    const box = await tab.boundingBox()
    expect(box?.width ?? 0).toBeGreaterThanOrEqual(44)
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44)
  }
  const ljos = await tabs.getByRole('button', { name: 'Talk with Ljós' }).boundingBox()
  expect(Math.abs((ljos?.x ?? 0) + (ljos?.width ?? 0) / 2 - 195)).toBeLessThan(3)
  // The Bad Day Plan is one press away here and on every page.
  await expect(page.getByRole('link', { name: 'Bad Day Plan' })).toBeVisible()

  // Every way to add, and every other place.
  await tabs.getByRole('button', { name: 'Add to your atlas' }).tap()
  const adding = page.getByRole('dialog', { name: 'Add to your atlas' })
  await expect(adding.getByRole('link')).toHaveCount(6)
  await adding.getByRole('button', { name: 'Close' }).tap()
  await expect(adding).toHaveCount(0)
  await tabs.getByRole('button', { name: 'More' }).tap()
  const more = page.getByRole('dialog')
  await expect(more.getByRole('link')).toHaveCount(12)
  await more.getByRole('link', { name: 'Settings' }).tap()
  await expect(more).toHaveCount(0)
  await expect(page.getByRole('heading', { level: 1, name: 'Settings' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Bad Day Plan' })).toBeVisible()
  expect(await overflows(page)).toBe(false)

  // Read past, the title of the page moves up beside the way back.
  const title = page.locator('.over-bar span')
  await expect(title).toHaveText('')
  await page.locator('.over').evaluate((over) => (over.scrollTop = 700))
  await expect(title).toHaveText('Settings')
  await page.getByRole('button', { name: 'Return to your atlas' }).tap()
  await expect(page).toHaveURL(/\/atlas$/)
  await expect(page.locator('.over')).toHaveCount(0)

  // Ljós fills the screen, and the tabs are under him.
  await tabs.getByRole('button', { name: 'Talk with Ljós' }).tap()
  const talk = page.getByRole('dialog', { name: 'Conversation with Ljós' })
  await expect(talk.getByLabel('Write to Ljós')).toBeVisible()
  await expect.poll(async () => (await talk.boundingBox())?.height).toBe(844)
  await talk.getByRole('button', { name: 'Put the conversation away' }).tap()
  await expect(talk).toHaveCount(0)
})

test('sheets and pages follow the finger', async ({ page }) => {
  await signIn(page)
  const finger = await page.context().newCDPSession(page)
  const panel = page.locator('.map-side')
  await expect(panel).toHaveClass(/folded/)
  await pull(page, finger, [120, 752], [0, -300])
  await expect(panel).not.toHaveClass(/folded/)
  await expect(page.getByRole('searchbox', { name: /Search/ }).or(page.getByPlaceholder('Search the atlas'))).toBeVisible()
  await page.waitForTimeout(400)
  await pull(page, finger, [195, 300], [0, 320])
  await expect(panel).toHaveClass(/folded/)

  // A sheet that is pulled a little comes back. Pulled down, it goes.
  await page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'More' }).tap()
  const more = page.getByRole('dialog')
  await expect(more).toBeVisible()
  await page.waitForTimeout(400)
  const top = (await more.boundingBox())?.y ?? 0
  await pull(page, finger, [195, top + 12], [0, 24])
  await expect.poll(async () => (await more.boundingBox())?.y).toBe(top)
  await pull(page, finger, [195, top + 12], [0, 420])
  await expect(more).toHaveCount(0)

  // From the left edge a page is moved aside, back to the atlas.
  await page.goto('/practices')
  await expect(page.getByRole('heading', { level: 1, name: 'Practices' })).toBeVisible()
  await page.waitForTimeout(400)
  await pull(page, finger, [5, 400], [260, 0])
  await expect(page).toHaveURL(/\/atlas$/)
})
