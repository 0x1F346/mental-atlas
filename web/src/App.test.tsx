import { render, screen, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import App from './App'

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
          ? { ljos: { state: 'listening', glow: 0.4 }, cards: [] }
          : []
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  render(<App />)
  expect(await screen.findByRole('link', { name: 'Sources' })).toBeInTheDocument()
  // Home is Ljós; the map has moved to /atlas, under Understand.
  expect(await screen.findByRole('img', { name: 'Ljós, listening' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Atlas' })).toHaveAttribute('href', '/atlas')
  const main = screen.getByRole('navigation', { name: 'Main' })
  expect(within(main).getByRole('group', { name: 'Capture' })).toContainElement(screen.getByRole('link', { name: 'Sources' }))
  expect(within(main).getByRole('group', { name: 'Understand' })).toContainElement(screen.getByRole('link', { name: 'Atlas' }))
  // The third layer has its first tool since M24. On home the way to Ljós is the button under him, not a corner copy.
  expect(within(main).getByRole('group', { name: 'Act' })).toContainElement(screen.getByRole('link', { name: 'Practices' }))
  expect(within(main).getByRole('group', { name: 'Act' })).toContainElement(screen.getByRole('link', { name: 'Experiments' }))
  expect(within(main).getByRole('group', { name: 'Act' })).toContainElement(screen.getByRole('link', { name: 'Library' }))
  expect(screen.getAllByRole('link', { name: 'Talk with Ljós' })).toHaveLength(1)
  expect(document.querySelector('.ljos-corner')).toBeNull()
})
