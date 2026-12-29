import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import App from './App'
import { mapOf } from './map/testMap'

afterEach(() => vi.unstubAllGlobals())

function stubFetch(status: number, body: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })),
  )
}

test('shows the sign-in form when nobody is signed in', async () => {
  stubFetch(401, { error: { code: 'not_signed_in', message: 'Sign in to continue.' } })
  render(<App />)
  expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument()
})

/** A signed-in owner with an empty atlas. Every call that was made is kept, in order. */
function signedIn(asked: string[] = []) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      asked.push(new URL(request.url).pathname.replace('/api/v1', ''))
      // Without the query: home is asked for with the day's start.
      const url = new URL(request.url).pathname
      const body = url.endsWith('/auth/me')
        ? { id: 'u1', email: 'owner@example.com', csrf_token: 't' }
        : url.endsWith('/home')
          ? {
              ljos: { state: 'listening', glow: 0.4 },
              cards: [
                { kind: 'check_in', title: 'How are you today?', href: '/check-in' },
                { kind: 'due', title: 'Medication', detail: 'For today', href: '/medication' },
              ],
            }
          : url.endsWith('/map')
            ? mapOf([])
            : url.endsWith('/overlays')
              ? { frameworks: [] }
              : []
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  return asked
}

test('shows the app when signed in', async () => {
  // Answer each route with its own shape: the map page loads as soon as the user is known,
  // and a map document without landmarks used to crash it before the nav was found.
  signedIn()
  render(<App />)
  // The atlas is home (D-130): the address is answered by it.
  // The first screen is loaded on demand, which takes longer on a busy machine.
  expect(await screen.findByRole('heading', { level: 1, name: 'Your atlas' }, { timeout: 5000 })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/atlas')
  expect(screen.getByRole('link', { name: 'Mental Atlas: your atlas' })).toHaveAttribute('href', '/atlas')

  // The top bar is a few words, not sixteen links.
  const main = screen.getByRole('navigation', { name: 'Main' })
  expect(within(main).getAllByRole('link').map((link) => link.textContent)).toEqual(['Review'])
  expect(within(main).getAllByRole('button').map((button) => button.textContent?.replace(/\d+$/, ''))).toEqual(
    expect.arrayContaining(['Understand', 'Act']),
  )
  fireEvent.click(within(main).getByRole('button', { name: 'Act' }))
  for (const name of ['Practices', 'Journeys', 'Experiments', 'Library']) {
    expect(within(main).getByRole('link', { name: new RegExp(`^${name}`) })).toBeInTheDocument()
  }
  fireEvent.click(within(main).getByRole('button', { name: 'Understand' }))
  expect(within(main).getByRole('link', { name: /^Timeline/ })).toHaveAttribute('href', '/atlas/timeline')
  // What home had for today is one short menu, there only while it holds something.
  fireEvent.click(await within(main).findByRole('button', { name: /^For today/ }))
  expect(within(main).getByRole('link', { name: 'How are you today?' })).toHaveAttribute('href', '/check-in')
  // Medication is away for now, everywhere.
  expect(document.body).not.toHaveTextContent(/medication/i)

  // Everything that feeds the atlas is behind one button.
  expect(screen.queryByRole('link', { name: /^Sources/ })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Add to your atlas' }))
  const sheet = screen.getByRole('dialog', { name: 'Add to your atlas' })
  expect(within(sheet).getByRole('link', { name: /^Sources/ })).toHaveAttribute('href', '/sources')
  fireEvent.click(within(sheet).getByRole('button', { name: 'Close' }))

  // Ljós is in the corner, once, and Alt+L is the keyboard way to him.
  expect(screen.getAllByRole('button', { name: 'Talk with Ljós' })).toHaveLength(1)
  fireEvent.keyDown(window, { code: 'KeyL', altKey: true })
  expect(await screen.findByRole('dialog', { name: 'Conversation with Ljós' })).toBeInTheDocument()
  fireEvent.keyDown(window, { code: 'KeyL', altKey: true })
  expect(screen.queryByRole('dialog')).toBeNull()
  window.history.pushState(null, '', '/')
})

test('a page lies over the atlas, which stays as it was, and the cross returns to it', async () => {
  window.history.pushState(null, '', '/atlas?chapter=childhood')
  const asked = signedIn()
  render(<App />)
  const atlas = (await screen.findByRole('heading', { level: 1, name: 'Your atlas' })).closest('main') as HTMLElement
  expect(atlas).not.toHaveAttribute('inert')
  expect(screen.queryByRole('button', { name: 'Return to your atlas' })).toBeNull()
  const maps = () => asked.filter((path) => path === '/map').length
  const before = maps()

  // Review opens over the atlas (D-135). The atlas is the same element, out of reach, not gone.
  fireEvent.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name: /^Review/ }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Review' })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/review')
  expect(atlas).toBeInTheDocument()
  expect(atlas).toHaveAttribute('inert')
  expect(atlas).toHaveAttribute('aria-hidden', 'true')
  expect(atlas).toHaveClass('away')
  expect(document.querySelector('.over-veil')).toHaveClass('on')
  // Only the page over it is a page to a reader, and the slider under it has not moved.
  expect(screen.getAllByRole('main')).toHaveLength(1)
  expect(atlas.querySelector('.chapters-rail')).toHaveAttribute('data-chapter', 'childhood')
  // Escape belongs to the page over the atlas now, not to the atlas.
  expect(maps()).toBe(before)

  // The cross is in the corner of every such page, and puts it away.
  vi.useFakeTimers()
  fireEvent.click(screen.getByRole('button', { name: 'Return to your atlas' }))
  expect(document.querySelector('.over')).toHaveClass('leaving')
  await vi.advanceTimersByTimeAsync(200)
  vi.useRealTimers()
  await vi.waitFor(() => expect(window.location.pathname).toBe('/atlas'))
  // The atlas is where it was left, and reads again what may have been added meanwhile.
  expect(window.location.search).toBe('?chapter=childhood')
  await vi.waitFor(() => expect(atlas).not.toHaveAttribute('inert'))
  expect(document.querySelector('.over-veil')).not.toHaveClass('on')
  await vi.waitFor(() => expect(maps()).toBeGreaterThan(before))
  window.history.pushState(null, '', '/')
})

test('the name of the app goes out to the whole Universe from wherever the atlas was', async () => {
  window.history.pushState(null, '', '/atlas')
  signedIn()
  render(<App />)
  const atlas = (await screen.findByRole('heading', { level: 1, name: 'Your atlas' })).closest('main') as HTMLElement
  // Into a part of life.
  fireEvent.click(within(await within(atlas).findByRole('list', { name: 'Parts of your life' })).getByRole('button', { name: /^Family/ }))
  expect(await within(atlas).findByRole('heading', { level: 2, name: 'Family' })).toBeInTheDocument()
  // From a page over it, the name puts the page away and steps all the way out (D-139).
  fireEvent.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name: /^Review/ }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Review' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Mental Atlas: your atlas' }))
  expect(await within(atlas).findByRole('heading', { level: 2, name: 'Your Universe' })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/atlas')
  expect(atlas).not.toHaveAttribute('inert')
  // And from inside the atlas itself.
  fireEvent.click(within(within(atlas).getByRole('list', { name: 'Parts of your life' })).getByRole('button', { name: /^Work/ }))
  expect(await within(atlas).findByRole('heading', { level: 2, name: 'Work & Interests' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Mental Atlas: your atlas' }))
  expect(await within(atlas).findByRole('heading', { level: 2, name: 'Your Universe' })).toBeInTheDocument()
  window.history.pushState(null, '', '/')
})

test('the cross goes back the way the owner came: to the sheet that adds, then to the atlas', async () => {
  window.history.pushState(null, '', '/atlas')
  signedIn()
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Add to your atlas' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('link', { name: /^Record/ }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Record' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Back to what you can add' }))
  expect(await screen.findByRole('dialog', { name: 'Add to your atlas' })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/atlas')
  // Escape on a page does the same.
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('link', { name: /^Record/ }))
  await screen.findByRole('heading', { level: 1, name: 'Record' })
  fireEvent.keyDown(document.body, { key: 'Escape' })
  expect(await screen.findByRole('dialog', { name: 'Add to your atlas' })).toBeInTheDocument()
  fireEvent.keyDown(document.body, { key: 'Escape' })
  expect(screen.queryByRole('dialog', { name: 'Add to your atlas' })).toBeNull()
})
