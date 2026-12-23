import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

import { EMAIL, PASSWORD, meetLjos, setReviewModes, signIn, waitForApi } from './helpers.ts'

const TITLE = 'E2E an invented weekend'
const GROUNDING = 'Feet on the floor. This will pass.'
const BEFORE = 'I feel hopeful about the weekend, and a little nervous.'
const AFTER = 'I felt lighter the morning after. I want to talk about it with my therapist.'

async function session(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  return { 'x-csrf-token': (await login.json()).csrf_token as string }
}

interface Listed {
  id: string
  stage: string
}

/** End any session, then remove every journey and the notes written around it. */
async function emptyJourneys(request: APIRequestContext) {
  const headers = await session(request)
  const listed = (await (await request.get('/api/v1/journeys')).json()) as { journeys: Listed[] }
  for (const row of listed.journeys) {
    if (row.stage === 'in_session') await request.patch(`/api/v1/journeys/${row.id}`, { headers, data: { stage: 'integrating' } })
    const full = (await (await request.get(`/api/v1/journeys/${row.id}`)).json()) as { entries: { source_id: string }[] }
    await request.delete(`/api/v1/journeys/${row.id}`, { headers })
    for (const entry of full.entries) await request.delete(`/api/v1/sources/${entry.source_id}`, { headers })
  }
  await request.post('/api/v1/auth/logout', { headers })
}

function overflows(page: Page): Promise<boolean> {
  return page.locator('html').evaluate((html) => html.scrollWidth > html.clientWidth)
}

let reviewBefore: Record<string, 'always' | 'off'> = {}

test.use({ viewport: { width: 390, height: 844 } })

test.beforeEach(async ({ request }) => {
  await waitForApi(request)
  await emptyJourneys(request)
  await meetLjos(request)
  reviewBefore = await setReviewModes(request, { note: 'off' })
})

test.afterEach(async ({ request }) => {
  await emptyJourneys(request)
  await setReviewModes(request, reviewBefore)
})

test('an invented journey passes through every stage, and Ljós is away while it is in session', async ({ page }) => {
  await signIn(page)
  await page.getByRole('link', { name: 'Journeys' }).click()
  await expect(page.getByRole('heading', { name: 'Journeys', level: 1 })).toBeVisible()

  // Preparing.
  await page.getByLabel('A name for it').fill(TITLE)
  await page.getByRole('button', { name: 'Start preparing' }).click()
  await expect(page.getByRole('heading', { name: TITLE, level: 1 })).toBeVisible()
  const standing = page.getByRole('checkbox', { name: /with my therapist\s+and with my prescriber/ })
  await expect(standing).toBeVisible()
  await standing.click()
  await expect(standing).toBeChecked()
  await page.getByLabel('Intention').fill('An invented intention.')
  await page.getByLabel('Grounding notes').fill(GROUNDING)
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Saved.')).toBeVisible()
  await page.getByRole('textbox', { name: 'A note while preparing' }).fill(BEFORE)
  await page.getByRole('button', { name: 'Keep this note' }).click()
  await expect(page.getByRole('list', { name: 'Notes before' })).toContainText('A note')

  // With no sitter it is not ready, and nothing offers a way around until it was refused.
  await page.getByRole('button', { name: 'Mark it ready', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Record who sits with you')
  await expect(page.getByRole('button', { name: 'Mark it ready without a sitter' })).toBeDisabled()
  await page.getByLabel('Their name').fill('Invented Sitter')
  await page.getByLabel('How to reach them').fill('+354 555 0100')
  await page.getByRole('button', { name: 'Mark it ready', exact: true }).click()
  await expect(page.getByText('Invented Sitter sits with you.')).toBeVisible()
  expect(await overflows(page)).toBe(false)

  // In session: one still screen.
  await page.getByRole('button', { name: 'Begin the session' }).click()
  await page.getByRole('button', { name: 'Yes, begin now' }).click()
  await expect(page.getByLabel('Your grounding notes')).toHaveText(GROUNDING)
  await expect(page.getByRole('link', { name: 'Call Invented Sitter' })).toHaveAttribute('href', 'tel:+3545550100')
  await expect(page.getByRole('navigation')).toHaveCount(0)
  await expect(page.getByRole('link', { name: /Ljós/ })).toHaveCount(0)
  await expect(page.getByRole('textbox')).toHaveCount(0)
  await page.getByRole('button', { name: 'Bad-day plan' }).click()
  expect(await overflows(page)).toBe(false)
  // Nothing on it moves.
  const moving = await page.locator('.journey-session *').evaluateAll(
    (all) => all.filter((one) => one.getAnimations().length > 0).length,
  )
  expect(moving).toBe(0)

  // The conversation routes are closed, and the journey's own page leads back here.
  const listed = await page.request.get('/api/v1/conversations')
  expect(listed.status()).toBe(409)
  expect(((await listed.json()) as { error: { code: string } }).error.code).toBe('journey_in_session')

  // Ending takes two taps.
  await page.getByRole('button', { name: 'End the session' }).click()
  await page.getByRole('button', { name: 'Tap again to end the session' }).click()

  // Integrating.
  await expect(page.getByRole('heading', { name: TITLE, level: 1 })).toBeVisible()
  await expect(page.getByText('Integrating')).toBeVisible()
  expect((await page.request.get('/api/v1/conversations')).status()).toBe(200)
  await page.getByRole('textbox', { name: 'A note on the days after' }).fill(AFTER)
  await page.getByRole('button', { name: 'Keep this note' }).click()
  const notes = page.getByRole('list', { name: 'Notes' })
  await expect(notes.getByRole('listitem')).toHaveCount(2)
  await notes.getByRole('checkbox', { name: 'Bring this to therapy' }).last().click()
  await expect(page.getByText('One note is marked to bring to therapy.', { exact: false })).toBeVisible()
  const ask = page.getByRole('checkbox', { name: 'Let Ljós ask how the days since have been' })
  await expect(ask).not.toBeChecked()

  // The note is a source of its own and is read into the atlas.
  const journey = ((await (await page.request.get('/api/v1/journeys')).json()) as { journeys: Listed[] }).journeys[0]
  await expect
    .poll(
      async () => {
        const full = (await (await page.request.get(`/api/v1/journeys/${journey?.id}`)).json()) as { entries: { source_status: string }[] }
        return full.entries.map((entry) => entry.source_status)
      },
      { timeout: 60_000 },
    )
    .toEqual(['ready', 'ready'])

  // It is named on the therapy page.
  await page.goto('/therapy')
  await expect(page.getByRole('list', { name: 'Notes from a journey to bring' })).toContainText(TITLE)

  // Closed.
  await page.goto(`/journeys/${journey?.id}`)
  await page.getByRole('button', { name: 'Close this journey' }).click()
  await expect(page.getByRole('button', { name: 'Open it again' })).toBeVisible()
  await expect(page.getByRole('textbox')).toHaveCount(0)
  expect(await overflows(page)).toBe(false)
})
