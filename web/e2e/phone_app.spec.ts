import { expect, test, type Page } from '@playwright/test'

import { EMAIL, meetLjos, PASSWORD, waitForApi } from './helpers.ts'

// What only the installed app does (D-181): finding the atlas, signing in without a cookie,
// and the lock. The phone itself is pretended: its plugins answer from the page.
test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })

test.beforeAll(async ({ request }) => {
  await waitForApi(request)
  await meetLjos(request)
})

type Say = (said: unknown) => void
interface Pretend {
  calls: string[]
  heard: Record<string, Say[]>
  refuse: boolean
  ahead: number
}

function pretend() {
  const plugin = (name: string, methods: string[], callbacks: string[] = []) => ({
    name,
    methods: [
      ...methods.map((method) => ({ name: method, rtype: 'promise' })),
      ...callbacks.map((method) => ({ name: method, rtype: 'callback' })),
    ],
  })
  const phone: Pretend = { calls: [], heard: {}, refuse: false, ahead: 0 }
  const now = Date.now.bind(Date)
  Date.now = () => now() + phone.ahead
  // The phone's own safe, which outlives a reload.
  const safe = () => JSON.parse(sessionStorage.getItem('safe') ?? '{}') as Record<string, string>
  const PluginHeaders = [
    plugin('SecureStorage', ['internalGetItem', 'internalSetItem', 'internalRemoveItem', 'internalGetPrefixedKeys']),
    plugin('BiometricAuthNative', ['checkBiometry', 'internalAuthenticate']),
    plugin('App', ['minimizeApp', 'removeListener'], ['addListener']),
    plugin('Keyboard', ['removeListener'], ['addListener']),
    plugin('SplashScreen', ['hide', 'show']),
    plugin('PrivacyScreen', ['enable', 'disable']),
    plugin('Haptics', ['impact', 'selectionChanged']),
  ]
  const nativePromise = async (name: string, method: string, options: { prefixedKey: string; data: string }) => {
    phone.calls.push(`${name}.${method}`)
    const kept = safe()
    switch (method) {
      case 'internalGetItem':
        return { data: kept[options.prefixedKey] ?? null }
      case 'internalSetItem':
        sessionStorage.setItem('safe', JSON.stringify({ ...kept, [options.prefixedKey]: options.data }))
        return {}
      case 'internalRemoveItem':
        sessionStorage.setItem('safe', JSON.stringify({ ...kept, [options.prefixedKey]: undefined }))
        return { success: true }
      case 'checkBiometry':
        return { isAvailable: true, strongBiometryIsAvailable: true, biometryType: 2, biometryTypes: [2], deviceIsSecure: true, reason: '', code: '' }
      case 'internalAuthenticate':
        if (phone.refuse) throw Object.assign(new Error('refused'), { code: 'userCancel' })
        return {}
      default:
        return {}
    }
  }
  const nativeCallback = (name: string, _method: string, options: { eventName: string }, say: Say) => {
    ;(phone.heard[`${name}:${options.eventName}`] ??= []).push(say)
    return options.eventName
  }
  Object.assign(globalThis, {
    phone,
    CapacitorCustomPlatform: { name: 'ios', plugins: {} },
    Capacitor: { PluginHeaders, nativePromise, nativeCallback },
  })
}

const say = (page: Page, event: string, said: object) =>
  page.evaluate(
    ([name, what]) => (globalThis as unknown as { phone: Pretend }).phone.heard[name as string]?.at(-1)?.(what),
    [event, said] as const,
  )
const set = (page: Page, what: Partial<Pretend>) =>
  page.evaluate((change) => void Object.assign((globalThis as unknown as { phone: Pretend }).phone, change), what)
const calls = (page: Page) => page.evaluate(() => (globalThis as unknown as { phone: Pretend }).phone.calls)

test('the app finds the atlas, signs in without a cookie, locks, and is signed out from Settings', async ({ page, context, baseURL }) => {
  await page.addInitScript(pretend)
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Where is your atlas?' })).toBeVisible()
  await page.getByLabel('Address').fill('http://atlas.example')
  await page.getByRole('button', { name: 'Continue' }).tap()
  await expect(page.getByRole('alert')).toContainText('has to begin with https://')
  await page.getByLabel('Address').fill(baseURL ?? '')
  await page.getByRole('button', { name: 'Continue' }).tap()

  await page.getByLabel('Email').fill(EMAIL)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).tap()
  const tabs = page.getByRole('navigation', { name: 'Main' })
  await expect(tabs).toBeVisible()
  expect(await context.cookies()).toEqual([])

  // Android's own way back shuts what is open first, and only then leaves the app.
  await tabs.getByRole('button', { name: 'More' }).tap()
  await expect(page.getByRole('dialog')).toBeVisible()
  await say(page, 'App:backButton', { canGoBack: false })
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await say(page, 'App:backButton', { canGoBack: false })
  await expect.poll(async () => (await calls(page)).at(-1)).toBe('App.minimizeApp')

  // Away for a minute, it is locked, and nothing under the lock can be reached.
  await set(page, { refuse: true })
  await say(page, 'App:appStateChange', { isActive: false })
  await set(page, { ahead: 61_000 })
  await say(page, 'App:appStateChange', { isActive: true })
  await expect(page.getByText('Your atlas is locked.')).toBeVisible()
  await expect(page.locator('.unlocked')).toHaveAttribute('inert', '')
  await set(page, { refuse: false })
  await page.getByRole('button', { name: 'Unlock' }).tap()
  await expect(tabs).toBeVisible()

  // Opened anew it asks who is there, and is still signed in.
  await page.reload()
  await expect(tabs).toBeVisible()
  expect(await calls(page)).toContain('BiometricAuthNative.internalAuthenticate')

  // Without the computer it says so, and tries again when asked.
  await page.route('**/api/v1/**', (route) => route.abort())
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Your atlas is out of reach' })).toBeVisible()
  await page.unroute('**/api/v1/**')
  await page.getByRole('button', { name: 'Try again' }).tap()
  await expect(tabs).toBeVisible()

  await tabs.getByRole('button', { name: 'More' }).tap()
  await page.getByRole('dialog').getByRole('link', { name: 'Settings' }).tap()
  const phones = page.getByRole('region', { name: 'Your phones' })
  await expect(phones.getByRole('checkbox', { name: /^Ask for my face/ })).toBeChecked()
  await phones.getByRole('button', { name: 'Sign out iPhone' }).tap()
  await expect(page.getByLabel('Password')).toBeVisible()
  const safe = await page.evaluate(() => sessionStorage.getItem('safe') ?? '')
  expect(safe).toContain('address')
  expect(safe).not.toContain('token')
})
