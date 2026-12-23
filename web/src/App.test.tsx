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

test('shows the app when signed in', async () => {
  // Answer each route with its own shape: the map page loads as soon as the user is known,
  // and a map document without landmarks used to crash it before the nav was found.
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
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
  render(<App />)
  // The atlas is home (D-130): the address is answered by it.
  expect(await screen.findByRole('heading', { level: 1, name: 'Your atlas' })).toBeInTheDocument()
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
