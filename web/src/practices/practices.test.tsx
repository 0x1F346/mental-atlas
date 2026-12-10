import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { CopingTool, Practice } from '../api/client'
import { aboutLine, steps } from './labels'
import { clock } from './Player'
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
    written_around: [],
    ...more,
  }
}

interface Sent {
  method: string
  path: string
  body: unknown
}

interface Stub {
  generating?: boolean
  outcome?: string | null
  practices?: Practice[]
  tools?: CopingTool[]
  answers?: Record<string, unknown>
}

/** Answer the page's lists, and keep every request. `answers` gives a body by "METHOD path". */
function stub({ practices = [], tools = [], answers = {}, generating = false, outcome = null }: Stub = {}) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const url = new URL(request.url)
      const path = url.pathname.replace('/api/v1', '')
      const json = { 'content-type': 'application/json' }
      const body = request.method === 'GET' || request.method === 'DELETE' ? null : await request.json().catch(() => null)
      sent.push({ method: request.method, path, body })
      if (request.method === 'DELETE') return new Response(null, { status: 204 })
      const given = answers[`${request.method} ${path}`]
      if (given !== undefined) return new Response(JSON.stringify(given), { status: request.method === 'POST' ? 201 : 200, headers: json })
      if (request.method !== 'GET') return new Response(JSON.stringify({ id: 'new' }), { status: request.method === 'POST' ? 201 : 200, headers: json })
      const answer =
        path === '/practices'
          ? { practices, coping_tools: tools, generating, last_generation: outcome }
          : path === '/practice-sessions'
            ? { sessions: [] }
            : { check_ins: [], tags: [] }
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

test('a generated practice is read, reworded and kept before it can be used', async () => {
  const sent = stub({
    practices: [
      practice('g1', 'Beside the tight chest', {
        origin: 'generated',
        status: 'draft',
        script: 'Sit.\n\nBreathe.',
        written_around: ['tight chest'],
      }),
    ],
  })
  show()
  const drafts = await screen.findByRole('list', { name: 'Drafts to read' })
  expect(drafts).toHaveTextContent('Written around: tight chest')
  // Nothing in the library offers it yet.
  expect(within(screen.getByRole('list', { name: 'Your practices' })).queryAllByRole('listitem')).toHaveLength(0)
  fireEvent.change(within(drafts).getByRole('textbox'), { target: { value: 'Sit.\n\nBreathe slowly.' } })
  fireEvent.click(within(drafts).getByRole('button', { name: /Keep it/ }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({
    method: 'PATCH',
    path: '/practices/g1',
    body: { script: 'Sit.\n\nBreathe slowly.', reviewed: true },
  })
  fireEvent.click(within(drafts).getByRole('button', { name: /Discard/ }))
  await waitFor(() => expect(changes(sent)).toHaveLength(2))
  expect(changes(sent)[1]).toMatchObject({ method: 'DELETE', path: '/practices/g1' })
})

test('asking for a practice says what became of it', async () => {
  const sent = stub({ outcome: 'nothing' })
  show()
  const ask = await screen.findByRole('button', { name: 'Write one from my atlas' })
  // An earlier outcome is not brought up until the owner asks.
  expect(screen.queryByText(/nothing from the last weeks/)).toBeNull()
  fireEvent.click(ask)
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'POST', path: '/practices/generate' })
  expect(await screen.findByText(/nothing from the last weeks/)).toBeInTheDocument()
})

test('while a practice is being written the page says so and does not ask again', async () => {
  stub({ generating: true })
  show()
  expect(await screen.findByRole('status')).toHaveTextContent('Being written')
  expect(screen.getByRole('button', { name: 'Write one from my atlas' })).toBeDisabled()
})

test('a session is begun, timed, ended and noted', async () => {
  const started = { id: 's1', practice_id: 'p1', started_at: '2027-03-01T08:00:00Z', ended_at: null, before_check_in_id: null, after_check_in_id: null, note_source_id: null }
  const sent = stub({
    practices: [practice('p1', 'Slow breathing')],
    answers: {
      'POST /practice-sessions': started,
      'PATCH /practice-sessions/s1': { ...started, ended_at: '2027-03-01T08:05:00Z' },
    },
  })
  expect(clock(0)).toBe('0:00')
  expect(clock(305.9)).toBe('5:05')
  show()
  fireEvent.click(await screen.findByRole('button', { name: /Begin\s*Slow breathing/ }))
  // The lists make way for the session.
  expect(screen.queryByRole('list', { name: 'Your practices' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Begin' }))
  const words = await screen.findByRole('list', { name: 'The practice' })
  expect(within(words).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Sit down.', 'Breathe out slowly.'])
  expect(screen.getByRole('timer')).toHaveTextContent(/0:0\d of about 5 minutes/)
  expect(changes(sent)[0]).toMatchObject({ method: 'POST', path: '/practice-sessions', body: { practice_id: 'p1', before_check_in_id: null } })

  fireEvent.click(screen.getByRole('button', { name: 'I’m done' }))
  const noteBox = await screen.findByLabelText(/A few words about it/)
  expect(changes(sent)[1]).toMatchObject({ method: 'PATCH', path: '/practice-sessions/s1', body: { end: true } })
  expect(screen.queryByRole('timer')).toBeNull()
  fireEvent.change(noteBox, { target: { value: '  My shoulders came down.  ' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save and close' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(3))
  expect(changes(sent)[2]).toMatchObject({
    method: 'PATCH',
    path: '/practice-sessions/s1',
    body: { end: false, after_check_in_id: null, note: 'My shoulders came down.' },
  })
  // Back to the lists.
  expect(await screen.findByRole('list', { name: 'Your practices' })).toBeInTheDocument()
})

test('a session can be closed with no note and no check-in, and nothing more is sent', async () => {
  const started = { id: 's1', practice_id: 'p1', started_at: '2027-03-01T08:00:00Z', ended_at: null, before_check_in_id: null, after_check_in_id: null, note_source_id: null }
  const sent = stub({
    practices: [practice('p1', 'Slow breathing')],
    answers: {
      'POST /practice-sessions': started,
      'PATCH /practice-sessions/s1': { ...started, ended_at: '2027-03-01T08:05:00Z' },
    },
  })
  show()
  fireEvent.click(await screen.findByRole('button', { name: /Begin\s*Slow breathing/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Begin' }))
  fireEvent.click(await screen.findByRole('button', { name: 'I’m done' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Close' }))
  expect(await screen.findByRole('list', { name: 'Your practices' })).toBeInTheDocument()
  expect(changes(sent)).toHaveLength(2)
})

test('“Not now” leaves without starting anything', async () => {
  const sent = stub({ practices: [practice('p1', 'Slow breathing')] })
  show()
  fireEvent.click(await screen.findByRole('button', { name: /Begin\s*Slow breathing/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Not now' }))
  expect(await screen.findByRole('list', { name: 'Your practices' })).toBeInTheDocument()
  expect(changes(sent)).toHaveLength(0)
})

test('a practice is linked to a coping tool from the atlas, and the link can be taken away', async () => {
  const sent = stub({
    practices: [practice('p1', 'Slow breathing'), practice('p2', 'Body scan', { coping_tool_id: 'n1', coping_tool_name: 'walking by the water' })],
    tools: [{ id: 'n1', name: 'walking by the water' }],
  })
  show()
  const first = await screen.findByRole('combobox', { name: /Linked to a coping tool in your atlas\s*: Slow breathing/ })
  expect(first).toHaveValue('')
  fireEvent.change(first, { target: { value: 'n1' } })
  await waitFor(() => expect(changes(sent)).toEqual([{ method: 'PATCH', path: '/practices/p1', body: { coping_tool_id: 'n1' } }]))
  const second = screen.getByRole('combobox', { name: /Linked to a coping tool in your atlas\s*: Body scan/ })
  expect(second).toHaveValue('n1')
  fireEvent.change(second, { target: { value: '' } })
  await waitFor(() => expect(changes(sent)[1]).toEqual({ method: 'PATCH', path: '/practices/p2', body: { coping_tool_id: null } }))
})

test('with no coping tool in the atlas nothing about linking is shown', async () => {
  stub({ practices: [practice('p1', 'Slow breathing')] })
  show()
  await screen.findByRole('list', { name: 'Your practices' })
  expect(screen.queryByRole('combobox', { name: /coping tool/ })).not.toBeInTheDocument()
  expect(screen.queryByText(/Ljós may mention/)).not.toBeInTheDocument()
})
