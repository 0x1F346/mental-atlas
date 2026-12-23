import { expect, test } from '@playwright/test'

import { EMAIL, PASSWORD, signIn, waitForApi } from './helpers.ts'

// The first meeting, from home to the lit map (plan v2 section 8.5; M12-T2). It needs an
// owner who has not met Ljós, so this file is named to run first on a fresh stack
// (`make e2e-scratch`); every other conversation test meets him through the API first.
// On a stack where they have already met, the test is skipped. Invented text only.
const OWNER_LINE = 'I felt dread before the review at work.'

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
})

test('meeting Ljós: he speaks first, hears a few things, and they appear on the map', async ({ page, request }) => {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  const companion = (await (await request.get('/api/v1/companion')).json()) as { onboarding_stage: string }
  await request.post('/api/v1/auth/logout', { headers })
  test.skip(companion.onboarding_stage !== 'new', 'The owner of this stack has already met Ljós.')

  await signIn(page)
  // In the corner of the atlas he asks to meet; the meeting itself is on his own page.
  await expect(page.getByRole('button', { name: 'Meet Ljós' })).toBeVisible()
  await page.goto('/talk')

  // He introduces himself before anything is written.
  const turns = page.getByRole('list', { name: 'Conversation' }).locator('> li')
  await expect(turns).toHaveCount(1)
  await expect(turns.nth(0)).toContainText('I am Ljós')
  await expect(turns.nth(0)).toContainText('tell me about yourself')
  await expect(page).toHaveURL(/\/talk\/[0-9a-f-]{36}$/)

  const input = page.getByLabel('Write to Ljós')
  await input.fill(OWNER_LINE)
  await input.press('Enter')
  await expect(turns).toHaveCount(3)

  // Ending the meeting, he says in his own words that it is going on the map.
  await page.getByRole('button', { name: 'End conversation' }).click()
  await expect(turns).toHaveCount(4)
  await expect(turns.nth(3)).toContainText('on your map')

  // What he heard waits for the owner first; from there the way leads to the map.
  await page.getByRole('link', { name: 'Look over what Ljós heard' }).click({ timeout: 60_000 })
  await expect(page).toHaveURL(/\/review\/[0-9a-f-]{36}\?then=atlas$/)
  await page.getByRole('button', { name: 'Approve all remaining' }).click()
  await page.getByRole('button', { name: 'Commit to the atlas' }).click()
  await expect(page).toHaveURL(/\/atlas/)
  const map = page.getByRole('group', { name: 'Map of your atlas' })
  await expect(map.getByRole('button', { name: /^Feeling: dread/ })).toBeVisible({ timeout: 60_000 })
  // What he heard lights the part of the map it is in; the rest stays dark.
  await expect(map.locator('.region[data-light="lit"]').first()).toBeAttached()
  await expect(map.locator('.region[data-light="dark"]').first()).toBeAttached()

  // What he noted is there to see, in the owner's exact words, and can be confirmed.
  await page.getByRole('link', { name: 'What Ljós noted' }).click()
  await expect(page).toHaveURL(/\/atlas\/noted$/)
  const noted = page.getByRole('region', { name: 'In your atlas' })
  await expect(noted).toContainText('I felt dread before the review at work')
  await noted.getByRole('button', { name: 'That is right' }).first().click()
  await expect(noted).toContainText('You said this is right, here')

  // Having met, he offers a conversation and no second introduction.
  await page.getByRole('link', { name: 'Mental Atlas' }).click()
  await expect(page.getByRole('button', { name: 'Talk with Ljós' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Meet Ljós' })).toHaveCount(0)
})
