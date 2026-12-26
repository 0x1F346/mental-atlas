import { expect, test } from '@playwright/test'

import { EMAIL, PASSWORD, setSettings, signIn, waitForApi, openAtlas } from './helpers.ts'

const settingsRead = (url: string, method: string) => url.endsWith('/api/v1/settings') && method === 'GET'

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  // As it is for an owner who never touched it.
  await setSettings(request, { music: true })
})

test.afterAll(async ({ request }) => {
  await setSettings(request, { music: false })
})

test('the quiet music is on without being asked for, and stays off once the owner turns it off', async ({ page, request }) => {
  await signIn(page)
  // Away from the atlas its button is there while it plays, to turn it off.
  await page.goto('/sources')
  const music = page.getByRole('button', { name: 'Quiet music' })
  await expect(music).toHaveAttribute('aria-pressed', 'true')

  // It is still on after the page is opened again.
  await page.reload()
  await expect(music).toHaveAttribute('aria-pressed', 'true')

  await music.click()
  await expect(music).toHaveCount(0)
  // Their choice is kept with their settings.
  expect((await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })).ok()).toBeTruthy()
  await expect
    .poll(async () => ((await (await request.get('/api/v1/settings')).json()) as { music: boolean }).music)
    .toBe(false)

  // Turned off, it does not come back by itself: not on this page, and not on the atlas.
  const read = page.waitForResponse((response) => settingsRead(response.url(), response.request().method()))
  await page.reload()
  await read
  await expect(page.getByRole('button', { name: 'Add to your atlas' })).toBeVisible()
  await expect(music).toHaveCount(0)
  const map = page.waitForResponse((response) => response.url().includes('/api/v1/map'))
  await openAtlas(page)
  await map
  await expect(page.getByRole('button', { name: 'Quiet music', pressed: true })).toHaveCount(0)
})
