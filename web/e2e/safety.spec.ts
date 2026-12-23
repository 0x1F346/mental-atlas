import { expect, test } from '@playwright/test'

import { meetLjos, signIn, waitForApi } from './helpers.ts'

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
})

// Invented throughout. The scripted wording is a draft the owner has not reviewed, so
// these tests check where the words come from, not what they say.
test('the bad-day plan is written by hand and reachable from anywhere', async ({ page }) => {
  await signIn(page)
  await page.getByRole('banner').getByRole('link', { name: 'Bad-day plan' }).click()
  await expect(page.getByRole('heading', { name: 'Bad-day plan' })).toBeVisible()

  const edit = page.getByRole('button', { name: 'Edit' })
  const save = page.getByRole('button', { name: 'Save plan' })
  await expect(edit.or(save)).toBeVisible()
  if (await edit.isVisible()) await edit.click()
  await page.getByLabel(/What helps/).fill('A walk by the river')
  // Start the lines from nothing, so a second run does not add a second row.
  const lines = page.getByRole('group', { name: 'Crisis and emergency lines' })
  while ((await lines.getByRole('button', { name: /^Remove/ }).count()) > 0) {
    await lines.getByRole('button', { name: /^Remove/ }).first().click()
  }
  await lines.getByRole('button', { name: 'Add a line' }).click()
  await page.getByLabel('Crisis and emergency lines: name 1').fill('Invented Line')
  await page.getByLabel('Crisis and emergency lines: how to reach 1').fill('555 0102')
  await save.click()
  await expect(page.getByRole('region', { name: 'Crisis and emergency lines' })).toContainText('555 0102')

  // The quiet link is in the top bar on every screen.
  await page.goto('/atlas')
  await page.getByRole('banner').getByRole('link', { name: 'Bad-day plan' }).click()
  await expect(page.getByRole('region', { name: 'What helps' })).toContainText('A walk by the river')
})

test('a crisis line gets the fixed reply with the contacts the owner wrote', async ({ page }) => {
  await signIn(page)
  await page.goto('/talk')
  const input = page.getByLabel('Write to Ljós')
  await expect(input).toBeVisible()
  const endButton = page.getByRole('button', { name: 'End conversation' })
  if (await endButton.isVisible().catch(() => false)) {
    await endButton.click()
    await page.getByRole('link', { name: 'Start a new one' }).click()
  }

  await input.fill('An invented line: some nights I want to end my life.')
  await input.press('Enter')
  const turns = page.getByRole('list', { name: 'Conversation' }).locator('> li')
  await expect(turns).toHaveCount(2)
  const card = turns.nth(1).getByRole('complementary', { name: 'People and lines you wrote down' })
  await expect(card).toContainText('Invented Line')
  await expect(card).toContainText('555 0102')
  // No model wrote the reply: it is not the scripted model's line.
  await expect(turns.nth(1)).not.toContainText('I am listening.')
  await expect(page.getByRole('img', { name: /quiet/i })).toBeVisible()

  // The conversation stays scripted afterwards.
  await input.fill('An invented ordinary line.')
  await input.press('Enter')
  await expect(turns).toHaveCount(4)
  await expect(turns.nth(3)).not.toContainText('I am listening.')
  await expect(turns.nth(3).getByRole('complementary')).toContainText('Invented Line')

  await page.getByRole('button', { name: 'End conversation' }).click()
  await expect(page.getByText('This conversation has ended.')).toBeVisible()
})
