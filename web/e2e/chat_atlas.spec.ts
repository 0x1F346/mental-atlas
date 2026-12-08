import { expect, test } from '@playwright/test'

import { meetLjos, signIn, waitForApi } from './helpers.ts'

// What the scripted model says when it has no script (atlas.providers.fakes).
const SCRIPTED_REPLY = 'I am listening. Tell me more when you are ready.'
const OWNER_LINE = `I felt dread before the review on run ${Date.now()}.`

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
})

test('a conversation becomes a source holding only what the owner said', async ({ page }) => {
  await signIn(page)
  await page.goto('/talk')
  const input = page.getByLabel('Write to Ljós')
  await expect(input).toBeVisible()
  const endButton = page.getByRole('button', { name: 'End conversation' })
  if (await endButton.isVisible().catch(() => false)) {
    await endButton.click()
    await page.getByRole('link', { name: 'Start a new one' }).click()
  }
  await input.fill(OWNER_LINE)
  await input.press('Enter')
  const turns = page.getByRole('list', { name: 'Conversation' }).locator('> li')
  await expect(turns).toHaveCount(2)
  await expect(turns.nth(1)).toContainText(SCRIPTED_REPLY)
  const conversationId = page.url().split('/').pop() ?? ''

  // Ending the conversation hands its turns to the worker at once.
  await page.getByRole('button', { name: 'End conversation' }).click()
  await expect(page.getByText('This conversation has ended.')).toBeVisible()

  let sourceId = ''
  await expect
    .poll(
      async () => {
        const found = await (await page.request.get(`/api/v1/conversations/${conversationId}`)).json()
        sourceId = found.source_id ?? ''
        if (!sourceId) return 'no source'
        const source = await (await page.request.get(`/api/v1/sources/${sourceId}`)).json()
        return source.status
      },
      { timeout: 30_000 },
    )
    .toMatch(/^(needs_review|ready)$/)

  await page.goto(`/sources/${sourceId}`)
  await expect(page.getByRole('heading', { name: /Conversation with Ljós/ })).toBeVisible()
  // The owner's words are the transcript. Nothing Ljós said is in it.
  await expect(page.getByRole('main')).toContainText(OWNER_LINE)
  await expect(page.getByRole('main')).not.toContainText(SCRIPTED_REPLY)
})
