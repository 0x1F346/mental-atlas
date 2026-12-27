import { expect, type APIRequestContext, type Page } from '@playwright/test'

export const EMAIL = process.env.ATLAS_SEED_USER_EMAIL ?? 'owner@example.com'
export const PASSWORD = process.env.ATLAS_SEED_USER_PASSWORD ?? 'atlas-dev'
export const TITLE_PREFIX = 'E2E '

/** Wait for the API behind the web server's proxy. */
export async function waitForApi(request: APIRequestContext) {
  await expect
    .poll(async () => (await request.get('/api/v1/health').catch(() => null))?.status() ?? 0, {
      timeout: 60_000,
    })
    .toBe(200)
}

/** Do something through the API as the seed user, signed in for as long as it takes. */
export async function asOwner<T>(
  request: APIRequestContext,
  work: (headers: { 'x-csrf-token': string }) => Promise<T>,
): Promise<T> {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  const result = await work(headers)
  await request.post('/api/v1/auth/logout', { headers })
  return result
}

/** Retract sources left behind by an earlier run, so the duplicate check does not trip. */
export async function removeTestSources(request: APIRequestContext) {
  await asOwner(request, async (headers) => {
    const sources = (await (await request.get('/api/v1/sources')).json()) as { id: string; title: string }[]
    // An answer to a question is named after the source it was asked about.
    for (const source of sources.filter((row) => row.title.replace('Answer about ', '').startsWith(TITLE_PREFIX))) {
      await request.delete(`/api/v1/sources/${source.id}`, { headers })
    }
  })
}

/**
 * End a conversation an earlier spec left open, so that `/talk` begins a new one. Asked of
 * the server: the page shows the box to write in before it has found the open conversation.
 */
export async function endConversations(request: APIRequestContext) {
  await asOwner(request, async (headers) => {
    const all = (await (await request.get('/api/v1/conversations')).json()) as { id: string; ended_at: string | null }[]
    for (const { id } of all.filter((row) => row.ended_at === null)) {
      expect((await request.post(`/api/v1/conversations/${id}/end`, { headers })).ok()).toBeTruthy()
    }
  })
}

type ReviewModes = Record<string, 'always' | 'off'>

export const REVIEW_OFF: ReviewModes = { therapy_session: 'off', voice_note: 'off', journal: 'off', archive: 'off', test_data: 'off' }

/** Set review per source kind for the seed user. Returns the modes it had, to put back. */
export async function setReviewModes(request: APIRequestContext, modes: ReviewModes): Promise<ReviewModes> {
  return asOwner(request, async (headers) => {
    const before = ((await (await request.get('/api/v1/settings')).json()) as { review_modes: ReviewModes })
      .review_modes
    const put = await request.put('/api/v1/settings', { data: { review_modes: modes }, headers })
    expect(put.ok()).toBeTruthy()
    return before
  })
}

/** Opens a place in the menu under the owner's own rune (D-164). */
export async function fromPersonMenu(page: Page, place: string) {
  await page.getByRole('button', { name: 'You', exact: true }).click()
  await page.getByRole('banner').getByRole('link', { name: place }).click()
}

/** Change the seed user's settings, as their own presses would. */
export async function setSettings(
  request: APIRequestContext,
  settings: { music?: boolean; hints_seen?: string[]; companion_framework?: string },
) {
  await asOwner(request, async (headers) => {
    expect((await request.put('/api/v1/settings', { data: settings, headers })).ok()).toBeTruthy()
  })
}

export const ALL_HINTS = ['review', 'rune', 'constellation', 'ljos']

/** Write a journal page through the API and wait until it has come as far as it can. */
export async function addPage(
  request: APIRequestContext,
  title: string,
  text: string,
  until: 'ready' | 'needs_review' = 'ready',
): Promise<string> {
  return asOwner(request, async (headers) => {
    const created = await request.post('/api/v1/sources', {
      data: { kind: 'journal', title, occurred_at: new Date().toISOString(), text },
      headers,
    })
    expect(created.ok()).toBeTruthy()
    const { id } = ((await created.json()) as { source: { id: string } }).source
    await expect
      .poll(async () => ((await (await request.get(`/api/v1/sources/${id}`)).json()) as { status: string }).status, {
        timeout: 60_000,
      })
      .toBe(until)
    return id
  })
}

export async function signIn(page: Page) {
  await page.goto('/')
  await page.getByLabel('Email').fill(EMAIL)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('button', { name: 'Add to your atlas' })).toBeVisible()
}

/** One of the ways to add to the atlas, opened from the sheet behind the button in the top bar (D-130). */
export async function openWay(page: Page, name: 'Check-in' | 'Journal' | 'Therapy' | 'Body signals' | 'Sources') {
  await page.getByRole('button', { name: 'Add to your atlas' }).click()
  await page
    .getByRole('dialog', { name: 'Add to your atlas' })
    .getByRole('link', { name: new RegExp(`^${name}`) })
    .click()
}

/** The form that adds a recording, a text or test data, on its own page (D-171). */
export async function openAddSource(page: Page) {
  await openWay(page, 'Sources')
  await page.getByRole('link', { name: 'Add a source' }).click()
}

/** A place in one of the top bar's two menus. */
export async function openPlace(page: Page, menu: 'Understand' | 'Act', name: string) {
  const main = page.getByRole('navigation', { name: 'Main' })
  // On a phone both menus are in one sheet.
  if ((page.viewportSize()?.width ?? 0) < 760) {
    await main.getByRole('button', { name: 'More' }).click()
    await page.getByRole('dialog').getByRole('link', { name: new RegExp(`^${name}`) }).click()
    return
  }
  await main.getByRole('button', { name: menu }).click()
  await main.getByRole('link', { name: new RegExp(`^${name}`) }).click()
}

/** The short menu of what is for today, opened. It is in the top bar only while it holds something. */
export async function openToday(page: Page) {
  const main = page.getByRole('navigation', { name: 'Main' })
  // On a phone it is a sheet behind a tab.
  if ((page.viewportSize()?.width ?? 0) < 760) {
    await main.getByRole('button', { name: /^Today/ }).click()
    return page.getByRole('dialog', { name: 'Today' })
  }
  await main.getByRole('button', { name: /^For today/ }).click()
  return main.getByRole('list')
}

/** The atlas, which is home. */
export async function openAtlas(page: Page) {
  await page.getByRole('link', { name: 'Mental Atlas: your atlas' }).click()
}

/**
 * Make sure the seed user has met Ljós, so a test about an ordinary conversation does not
 * begin with his introduction. Does nothing when they have met. The first meeting itself
 * is tested in `00_first_meeting.spec.ts`, which runs first on a fresh stack.
 */
export async function meetLjos(request: APIRequestContext) {
  const login = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const headers = { 'x-csrf-token': (await login.json()).csrf_token as string }
  const companion = (await (await request.get('/api/v1/companion')).json()) as { onboarding_stage: string }
  if (companion.onboarding_stage === 'new') {
    const started = await request.post('/api/v1/conversations', { data: { opening: 'first_meeting' }, headers })
    expect(started.ok()).toBeTruthy()
    const { id } = (await started.json()) as { id: string }
    const said = await request.post(`/api/v1/conversations/${id}/turns`, {
      data: { text: 'An invented hello.' },
      headers,
    })
    expect(said.ok()).toBeTruthy()
    expect((await request.post(`/api/v1/conversations/${id}/end`, { headers })).ok()).toBeTruthy()
  }
  await request.post('/api/v1/auth/logout', { headers })
}
