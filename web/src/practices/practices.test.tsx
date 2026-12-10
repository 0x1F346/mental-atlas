import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { Practice } from '../api/client'
import { aboutLine, steps } from './labels'
import PracticesPage from './PracticesPage'

afterEach(async () => {
  // Unmount first, and let a request already on its way finish against the stub:
  // nothing may reach the real network.
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
})

function practice(id: string, title: string, more: Partial<Practice> = {}): Practice {
  return {
    id,
    kind: 'breathwork',
    title,
    origin: 'built_in',
    script: 'Sit down.\n\nBreathe out slowly.',
    url: null,
    minutes: 5,
    status: 'ready',
    coping_tool_id: null,
    ...more,
  }
}

interface Sent {
  method: string
  path: string
  body: unknown
}

interface Stub {
  practices?: Practice[]
  answers?: Record<string, unknown>
}

/** Answer the page's lists, and keep every request. `answers` gives a body by "METHOD path". */
function stub({ practices = [], answers = {} }: Stub = {}) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const url = new URL(request.url)
      const path = url.pathname.replace('/api/v1', '')
      const json = { 'content-type': 'application/json' }
      const body = request.method === 'GET' || request.method === 'DELETE' ? null : await request.json()
      sent.push({ method: request.method, path, body })
      if (request.method === 'DELETE') return new Response(null, { status: 204 })
      const given = answers[`${request.method} ${path}`]
      if (given !== undefined) return new Response(JSON.stringify(given), { status: request.method === 'POST' ? 201 : 200, headers: json })
      if (request.method !== 'GET') return new Response(JSON.stringify({ id: 'new' }), { status: request.method === 'POST' ? 201 : 200, headers: json })
      const answer = path === '/practices' ? { practices } : path === '/practice-sessions' ? { sessions: [] } : {}
      return new Response(JSON.stringify(answer), { status: 200, headers: json })
    }),
  )
  return sent
}

function show() {
  return render(
    <MemoryRouter>
      <PracticesPage />
    </MemoryRouter>,
  )
}

const changes = (sent: Sent[]) => sent.filter((request) => request.method !== 'GET')

test('a practice is described in a line, and its script is read as steps', () => {
  expect(aboutLine(practice('p1', 'Slow breathing'))).toBe('Breathing · Built in · about 5 minutes')
  expect(aboutLine(practice('p2', 'An app', { origin: 'link', kind: 'meditation', minutes: null }))).toBe('Meditation · Your own link')
  expect(aboutLine(practice('p3', 'One minute', { kind: 'other', minutes: 1 }))).toBe('Other · Built in · about a minute')
  expect(steps('One.\n\nTwo.\n \nThree.\n')).toEqual(['One.', 'Two.', 'Three.'])
})

test('the library lists what there is; a built-in practice cannot be removed', async () => {
  stub({
    practices: [
      practice('p1', 'Slow breathing'),
      practice('p2', 'An app', { origin: 'link', script: '', url: 'https://app.invalid/x' }),
      practice('p3', 'A draft', { origin: 'generated', status: 'draft' }),
    ],
  })
  show()
  const list = await screen.findByRole('list', { name: 'Your practices' })
  const rows = within(list).getAllByRole('listitem')
  // A draft is not offered until it has been read and kept.
  expect(rows).toHaveLength(2)
  expect(rows[0]).toHaveTextContent('Breathe out slowly.')
  expect(within(rows[0] as HTMLElement).queryByRole('button', { name: /Remove/ })).toBeNull()
  expect(within(rows[1] as HTMLElement).getByRole('link', { name: 'Open the link' })).toHaveAttribute('href', 'https://app.invalid/x')
  expect(within(rows[1] as HTMLElement).getByRole('link', { name: 'Open the link' })).toHaveAttribute('rel', 'noreferrer')
  expect(within(rows[1] as HTMLElement).getByRole('button', { name: /Remove\s*An app/ })).toBeInTheDocument()
})

test('a link to the owner’s own app is added', async () => {
  const sent = stub()
  show()
  const form = await screen.findByRole('form', { name: 'Add a link' })
  fireEvent.change(within(form).getByLabelText('Name'), { target: { value: 'Body scan' } })
  fireEvent.change(within(form).getByLabelText('Link'), { target: { value: 'https://app.invalid/body' } })
  fireEvent.change(within(form).getByLabelText('Minutes (optional)'), { target: { value: '20' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Add this link' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({
    method: 'POST',
    path: '/practices',
    body: { title: 'Body scan', url: 'https://app.invalid/body', kind: 'meditation', minutes: 20 },
  })
})
