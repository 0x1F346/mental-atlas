import { expect, test, type APIRequestContext } from '@playwright/test'

import { EMAIL, meetLjos, PASSWORD, removeTestSources, REVIEW_OFF, setReviewModes, signIn, TITLE_PREFIX, waitForApi } from './helpers.ts'

// An invented life in five concepts: one person in two chapters, one thing in each of
// three, and one that nobody gave a time.
const LIFE = {
  person: [{ name: 'Aunt Vera', life_area: 'family', relationship_to_owner: 'aunt', count: 2, about: ['when I was seven', '2019'] }],
  event: [
    { name: 'the rope swing', life_area: 'family', about: ['when I was seven'] },
    { name: 'the exam hall', life_area: 'work', about: ['2005'] },
  ],
  situation: [{ name: 'the night shifts', life_area: 'work', about: ['2019'] }],
  feeling: [{ name: 'a low hum', life_area: 'self' }],
  relationships: [
    { type: 'INVOLVES', from: 'the rope swing', to: 'Aunt Vera' },
    { type: 'INVOLVES', from: 'the night shifts', to: 'Aunt Vera' },
  ],
}
const AGES = { adolescence_from: 13, adulthood_from: 18 }

let reviewModes: Awaited<ReturnType<typeof setReviewModes>> | null = null

async function asOwner(request: APIRequestContext, act: (headers: Record<string, string>) => Promise<void>) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  await act(headers)
  await request.post('/api/v1/auth/logout', { headers })
}

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
  await removeTestSources(request)
  reviewModes = await setReviewModes(request, REVIEW_OFF)
  await asOwner(request, async (headers) => {
    const made = await request.post('/api/v1/sources', {
      headers,
      data: { kind: 'test_data', title: `${TITLE_PREFIX}An invented life`, occurred_at: '2026-01-10T18:00:00Z', test_data: LIFE },
    })
    expect(made.status()).toBe(201)
    const { id } = ((await made.json()) as { source: { id: string } }).source
    await expect
      .poll(async () => ((await (await request.get(`/api/v1/sources/${id}`)).json()) as { status: string }).status, { timeout: 60_000 })
      .toBe('ready')
  })
})

test.afterAll(async ({ request }) => {
  await asOwner(request, async (headers) => {
    await request.put('/api/v1/chapters', { headers, data: { birth_year: null, ...AGES } })
  })
  await removeTestSources(request)
  if (reviewModes) await setReviewModes(request, reviewModes)
})

test('the slider moves through the chapters of a life, and the owner can say when things were', async ({ page }) => {
  await signIn(page)
  await page.goto('/atlas')
  const sky = page.getByRole('group', { name: 'Map of your atlas' })
  const rune = (name: string) => sky.getByRole('button', { name: new RegExp(`: ${name} \\(`) })
  const slider = page.getByRole('slider', { name: 'Chapter' })
  await expect(rune('the exam hall')).toBeAttached()

  // Without a year of birth, only an age finds its chapter. A year does once it is given.
  await page.getByRole('button', { name: /^When things were: / }).click()
  const card = page.getByRole('complementary', { name: 'When things were' })
  await expect(card.getByRole('group', { name: 'When was the exam hall?' })).toBeVisible()
  await card.getByLabel('The year you were born').fill('1990')
  await card.getByRole('form', { name: 'When your chapters were' }).getByRole('button', { name: 'Save' }).click()
  await expect(card.getByRole('group', { name: 'When was the exam hall?' })).toHaveCount(0)
  await expect(card.getByRole('group', { name: 'When was a low hum?' })).toBeVisible()
  await card.getByRole('button', { name: 'Close the panel' }).click()

  // With the keyboard, from one end to the other.
  await page.getByRole('button', { name: /^Childhood, / }).click()
  await expect(slider).toHaveAttribute('aria-valuetext', 'Childhood')
  await expect(rune('the rope swing')).toBeAttached()
  await expect(rune('Aunt Vera')).toBeAttached()
  await expect(rune('the exam hall')).toHaveCount(0)
  await expect(rune('the night shifts')).toHaveCount(0)
  await expect(rune('a low hum')).toHaveCount(0)
  await slider.focus()
  await page.keyboard.press('ArrowRight')
  await expect(slider).toHaveAttribute('aria-valuetext', 'Adolescence')
  await expect(rune('the exam hall')).toBeAttached()
  await expect(rune('Aunt Vera')).toHaveCount(0)
  await page.keyboard.press('ArrowRight')
  await expect(page).toHaveURL(/chapter=adulthood/)
  await expect(rune('Aunt Vera')).toBeAttached()
  await expect(rune('the rope swing')).toHaveCount(0)

  // What has no time waits in the last chapter. The owner's word moves it, and it is followed.
  await page.getByRole('searchbox').fill('a low hum')
  await page.keyboard.press('Enter')
  await page.locator('.search-results').getByRole('button', { name: /a low hum/ }).click()
  const when = page.getByRole('region', { name: 'When this was' })
  await when.getByRole('button', { name: 'Childhood' }).click()
  await when.getByRole('button', { name: 'Save' }).click()
  await expect(slider).toHaveAttribute('aria-valuetext', 'Childhood')
  await expect(rune('a low hum')).toBeAttached()

  // It is still so after the page is opened again.
  await page.reload()
  await expect(slider).toHaveAttribute('aria-valuetext', 'Childhood')
  await expect(rune('a low hum')).toBeAttached()
})

test('on a phone the slider fits the screen and nothing scrolls sideways', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await signIn(page)
  await page.goto('/atlas?chapter=childhood')
  const chapters = page.getByRole('region', { name: 'Chapters of your life' })
  await expect(chapters).toBeVisible()
  const box = await chapters.boundingBox()
  expect(box?.x).toBeGreaterThanOrEqual(0)
  expect((box?.x ?? 0) + (box?.width ?? 999)).toBeLessThanOrEqual(390)
  expect(await page.evaluate('document.documentElement.scrollWidth')).toBeLessThanOrEqual(390)
  await page.getByRole('button', { name: /^Adulthood, / }).click()
  await expect(page).toHaveURL(/chapter=adulthood/)
})
