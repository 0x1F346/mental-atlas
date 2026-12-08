import { expect, test } from '@playwright/test'

import { meetLjos, signIn, waitForApi } from './helpers.ts'

// What the scripted model says when it has no script (atlas.providers.fakes).
const SCRIPTED_REPLY = 'I am listening. Tell me more when you are ready.'

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
})

test('a conversation with Ljós runs, is stored and can be ended', async ({ page }) => {
  await signIn(page)
  await page.getByRole('link', { name: 'Talk with Ljós' }).click()

  // An earlier run may have left a conversation open; end it so this one starts clean.
  const input = page.getByLabel('Write to Ljós')
  await expect(input).toBeVisible()
  const endButton = page.getByRole('button', { name: 'End conversation' })
  if (await endButton.isVisible().catch(() => false)) {
    await endButton.click()
    await page.getByRole('link', { name: 'Start a new one' }).click()
  }

  await input.fill('An invented line about a long week.')
  await input.press('Enter')
  const turns = page.getByRole('list', { name: 'Conversation' }).getByRole('listitem')
  await expect(turns).toHaveCount(2)
  await expect(turns.nth(0)).toContainText('An invented line about a long week.')
  await expect(turns.nth(1)).toContainText(SCRIPTED_REPLY)
  await expect(page).toHaveURL(/\/talk\/[0-9a-f-]{36}$/)
  await expect(input).toHaveValue('')

  await input.fill('And a second line.')
  await page.getByRole('button', { name: 'Send' }).click()
  await expect(turns).toHaveCount(4)

  // The turns are stored: they are there after a reload, and /talk finds the open conversation.
  await page.reload()
  await expect(turns).toHaveCount(4)
  await page.goto('/talk')
  await expect(page).toHaveURL(/\/talk\/[0-9a-f-]{36}$/)
  await expect(turns.nth(2)).toContainText('And a second line.')

  await page.getByRole('button', { name: 'End conversation' }).click()
  await expect(page.getByText('This conversation has ended.')).toBeVisible()
  await expect(input).toHaveCount(0)
  await page.getByRole('link', { name: 'Start a new one' }).click()
  await expect(page).toHaveURL(/\/talk$/)
  await expect(turns).toHaveCount(0)
})
