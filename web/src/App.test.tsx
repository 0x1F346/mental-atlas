import { render, screen } from '@testing-library/react'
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
      const url = request.url
      const body = url.endsWith('/auth/me')
        ? { id: 'u1', email: 'owner@example.com', csrf_token: 't' }
        : url.endsWith('/map')
          ? { layout_version: 1, size: 1000, regions: [], landmarks: [] }
          : []
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  render(<App />)
  expect(await screen.findByRole('link', { name: 'Sources' })).toBeInTheDocument()
})
