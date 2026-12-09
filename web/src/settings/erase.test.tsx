import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import DeleteEverythingSection from './DeleteEverythingSection'

afterEach(() => vi.unstubAllGlobals())

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })

function stub(answer: () => Response, jobs: { status: string; error: string | null }[] = []) {
  const bodies: unknown[] = []
  let asked = 0
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      if (request.method === 'POST') {
        bodies.push(await request.json())
        return answer()
      }
      return json({ id: 'j1', ...jobs[Math.min(asked++, jobs.length - 1)] })
    }),
  )
  return bodies
}

function confirmWith(password: string) {
  fireEvent.click(screen.getByRole('button', { name: 'Delete everything…' }))
  if (password) fireEvent.change(screen.getByLabelText('Password'), { target: { value: password } })
}

test('nothing is asked of the server until the owner confirms with a password', () => {
  const bodies = stub(() => json({ id: 'j1', status: 'queued', error: null }, 202))
  render(<DeleteEverythingSection />)
  expect(screen.queryByLabelText('Password')).toBeNull()
  confirmWith('')
  expect(screen.getByRole('button', { name: 'Delete everything for good' })).toBeDisabled()
  expect(screen.getByText(/export everything first/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Keep it' }))
  expect(screen.queryByLabelText('Password')).toBeNull()
  expect(bodies).toEqual([])
})

test('with the password, everything is deleted and the page says so', async () => {
  const bodies = stub(() => json({ id: 'j1', status: 'queued', error: null }, 202), [
    { status: 'running', error: null },
    { status: 'succeeded', error: null },
  ])
  render(<DeleteEverythingSection />)
  confirmWith('an-invented-password')
  fireEvent.click(screen.getByRole('button', { name: 'Delete everything for good' }))
  expect(await screen.findByRole('button', { name: 'Deleting…' })).toBeDisabled()
  expect(await screen.findByRole('status', {}, { timeout: 5000 })).toHaveTextContent('Everything is deleted.')
  expect(bodies).toEqual([{ password: 'an-invented-password' }])
  expect(screen.queryByLabelText('Password')).toBeNull()
})

test('a wrong password deletes nothing and says so', async () => {
  stub(() => json({ error: { code: 'wrong_password', message: 'That is not your password. Nothing was deleted.' } }, 403))
  render(<DeleteEverythingSection />)
  confirmWith('a-wrong-guess')
  fireEvent.click(screen.getByRole('button', { name: 'Delete everything for good' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Nothing was deleted.')
  expect(screen.getByLabelText('Password')).toBeEnabled()
})
