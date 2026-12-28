import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import { AuthProvider } from '../auth'
import { sentenceOf, setOwnerName } from '../map/relationships'
import ProfilePage, { guessName } from './ProfilePage'

afterEach(() => {
  setOwnerName(null)
  vi.unstubAllGlobals()
})

const json = (body: unknown) =>
  new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })

test('an address that looks like a name is only offered as one', () => {
  expect(guessName('robin@example.com')).toBe('Robin')
  expect(guessName('robin.hale@example.com')).toBe('Robin')
  expect(guessName('owner@example.com')).toBe('')
  expect(guessName('r2d2@example.com')).toBe('')
})

test('the name is saved on the rune of the owner, and sentences know it is them', async () => {
  let name: string | null = null
  const sent: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname
      if (request.method === 'PATCH') {
        expect(path).toBe('/api/v1/nodes/n1')
        const body = await request.json()
        sent.push(body)
        name = body.changes.name
        return json({ id: 'j1', status: 'succeeded', error: null })
      }
      if (path.endsWith('/profile')) return json({ node_id: 'n1', name })
      return json({ id: 'u1', email: 'robin@example.com', csrf_token: 't', name })
    }),
  )
  render(
    <MemoryRouter>
      <AuthProvider>
        <ProfilePage />
      </AuthProvider>
    </MemoryRouter>,
  )
  fireEvent.change(screen.getByLabelText('Your name'), { target: { value: 'Robin' } })
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled())
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Saved.')
  expect(sent).toEqual([{ changes: { name: 'Robin' }, confirm: false, reason: null }])
  // The name reaches the sentences when the account has been read again.
  await vi.waitFor(() => expect(sentenceOf('Robin', 'HOLDS', 'I am too much')).toBe('You hold “I am too much”'))
})
