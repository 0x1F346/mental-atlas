import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import HomePage from '../home/HomePage'
import { formatDay, formatWhen, fromLocalInput, toLocalInput } from './labels'
import TherapyPage from './TherapyPage'

afterEach(async () => {
  // Unmount first, and let a request already on its way finish against the stub:
  // nothing may reach the real network.
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
})

const AHEAD = new Date(Date.now() + 2 * 24 * 3600 * 1000).toISOString()
const PAST = new Date(Date.now() - 9 * 24 * 3600 * 1000).toISOString()

const SESSION = {
  id: 's1',
  kind: 'therapy_session',
  title: 'An invented session',
  occurred_at: PAST,
  status: 'ready',
  language: null,
  created_at: PAST,
}
const JOURNAL = { ...SESSION, id: 's2', kind: 'journal', title: 'An invented entry' }

function appointment(id: string, at: string, more: object = {}) {
  return { id, at, notes_for_session: '', source_id: null, source_title: null, ...more }
}

function homework(id: string, text: string, more: object = {}) {
  return { id, text, state: 'open', origin: 'owner', due_on: null, done_at: null, from_source_id: null, ...more }
}

interface Sent {
  method: string
  path: string
  body: unknown
}

/** Answer the hub's three lists, and keep every request that changes something. */
function stubHub(appointments: unknown[] = [], items: unknown[] = [], sources: unknown[] = [SESSION, JOURNAL]) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      const json = { 'content-type': 'application/json' }
      if (request.method !== 'GET') {
        sent.push({ method: request.method, path, body: request.method === 'DELETE' ? null : await request.json() })
        if (request.method === 'DELETE') return new Response(null, { status: 204 })
        return new Response(JSON.stringify(path.startsWith('/homework') ? items[0] ?? homework('new', 'x') : appointments[0] ?? appointment('new', AHEAD)), {
          status: request.method === 'POST' ? 201 : 200,
          headers: json,
        })
      }
      const body =
        path === '/therapy/appointments' ? { appointments } : path === '/homework' ? { homework: items } : sources
      return new Response(JSON.stringify(body), { status: 200, headers: json })
    }),
  )
  return sent
}

/** The item at a place in a list, which must be there. */
function at<T>(items: T[], index: number): T {
  const item = items[index]
  if (item === undefined) throw new Error(`nothing at ${index}`)
  return item
}

function show() {
  render(
    <MemoryRouter>
      <TherapyPage />
    </MemoryRouter>,
  )
}

test('the hub shows what is coming up, the homework and the sessions', async () => {
  stubHub(
    [appointment('a1', AHEAD, { notes_for_session: 'Ask about the review.' }), appointment('a0', PAST)],
    [homework('h1', 'Write down one thing each evening', { due_on: '2027-02-10' })],
  )
  show()
  const coming = await screen.findByRole('list', { name: 'Coming up' })
  expect(within(coming).getAllByRole('listitem')).toHaveLength(1)
  expect(within(coming).getByText(formatWhen(AHEAD))).toBeInTheDocument()
  expect(within(coming).getByText('Ask about the review.')).toBeInTheDocument()
  // An appointment that has been is kept out of the way.
  expect(within(screen.getByRole('list', { name: 'Earlier appointments' })).getAllByRole('listitem')).toHaveLength(1)
  const todo = screen.getByRole('list', { name: 'Homework to do' })
  expect(within(todo).getByText('Write down one thing each evening')).toBeInTheDocument()
  expect(within(todo).getByText(`By ${formatDay('2027-02-10')}`)).toBeInTheDocument()
  // Only therapy sessions are listed, each a link to its page.
  const sessions = screen.getByRole('list', { name: 'Sessions' })
  expect(within(sessions).getByRole('link', { name: 'An invented session' })).toHaveAttribute('href', '/sources/s1')
  expect(within(sessions).queryByText('An invented entry')).not.toBeInTheDocument()
})

test('an empty hub says so and offers each way in', async () => {
  stubHub([], [], [])
  show()
  expect(await screen.findByText('Nothing is coming up.')).toBeInTheDocument()
  expect(screen.getByText('Nothing on the list.')).toBeInTheDocument()
  expect(screen.getByText('No session has been added yet.')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Add a session' })).toHaveAttribute('href', '/sources')
})

test('an appointment is added with the time in this device’s zone', async () => {
  const sent = stubHub()
  show()
  const field = await screen.findByLabelText('Add an appointment')
  const add = at(screen.getAllByRole('button', { name: 'Add' }), 0)
  expect(add).toBeDisabled()
  fireEvent.change(field, { target: { value: '2027-02-11T14:00' } })
  fireEvent.click(add)
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(at(sent, 0)).toEqual({
    method: 'POST',
    path: '/therapy/appointments',
    body: { at: new Date('2027-02-11T14:00').toISOString(), notes_for_session: '' },
  })
})

test('an appointment’s time and notes are changed together, and a session attached', async () => {
  const sent = stubHub([appointment('a1', AHEAD)])
  show()
  const coming = await screen.findByRole('list', { name: 'Coming up' })
  fireEvent.change(within(coming).getByLabelText('Recording of this session'), { target: { value: 's1' } })
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(at(sent, 0)).toEqual({ method: 'PATCH', path: '/therapy/appointments/a1', body: { source_id: 's1' } })

  fireEvent.click(within(screen.getByRole('list', { name: 'Coming up' })).getByRole('button', { name: 'Change' }))
  fireEvent.change(screen.getByLabelText('Notes to take along'), { target: { value: 'An invented note.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(sent).toHaveLength(2))
  expect(at(sent, 1).body).toEqual({ at: fromLocalInput(toLocalInput(AHEAD)), notes_for_session: 'An invented note.' })
})

test('an appointment with a recording links to it and can let it go', async () => {
  const sent = stubHub([appointment('a0', PAST, { source_id: 's1', source_title: 'An invented session' })])
  show()
  const earlier = await screen.findByRole('list', { name: 'Earlier appointments' })
  expect(within(earlier).getByRole('link', { name: 'An invented session' })).toHaveAttribute('href', '/sources/s1')
  fireEvent.click(within(earlier).getByRole('button', { name: 'Take it off' }))
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(at(sent, 0).body).toEqual({ source_id: null })
})

test('homework is added, finished, dropped and taken up again', async () => {
  const sent = stubHub([], [homework('h1', 'Call Ruth on Sunday'), homework('h2', 'An old one', { state: 'done' })])
  show()
  fireEvent.change(await screen.findByLabelText('Add something to do'), { target: { value: 'Go for a run' } })
  fireEvent.change(at(screen.getAllByLabelText('By (optional)'), 0), { target: { value: '2027-02-12' } })
  fireEvent.click(at(screen.getAllByRole('button', { name: 'Add' }), 1))
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(at(sent, 0)).toEqual({ method: 'POST', path: '/homework', body: { text: 'Go for a run', due_on: '2027-02-12' } })

  const todo = screen.getByRole('list', { name: 'Homework to do' })
  fireEvent.click(within(todo).getByRole('button', { name: 'Done' }))
  await waitFor(() => expect(sent).toHaveLength(2))
  expect(at(sent, 1)).toEqual({ method: 'PATCH', path: '/homework/h1', body: { state: 'done' } })
  fireEvent.click(within(screen.getByRole('list', { name: 'Homework to do' })).getByRole('button', { name: 'Drop' }))
  await waitFor(() => expect(sent).toHaveLength(3))
  expect(at(sent, 2).body).toEqual({ state: 'dropped' })

  const closed = screen.getByRole('list', { name: 'Done or dropped' })
  fireEvent.click(within(closed).getByRole('button', { name: 'Take up again' }))
  await waitFor(() => expect(sent).toHaveLength(4))
  expect(at(sent, 3)).toEqual({ method: 'PATCH', path: '/homework/h2', body: { state: 'open' } })
})

test('a suggestion is not on the list until the owner takes it', async () => {
  const sent = stubHub([], [homework('h1', 'Stop avoiding Dana and just answer', { state: 'proposed', origin: 'intention' })])
  show()
  const suggested = await screen.findByRole('list', { name: 'Suggested homework' })
  expect(within(suggested).getByText('From something you said you meant to do')).toBeInTheDocument()
  expect(screen.getByText('Nothing on the list.')).toBeInTheDocument()
  fireEvent.click(within(suggested).getByRole('button', { name: 'Take it' }))
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(at(sent, 0).body).toEqual({ state: 'open' })
  fireEvent.click(within(screen.getByRole('list', { name: 'Suggested homework' })).getByRole('button', { name: 'Not for me' }))
  await waitFor(() => expect(sent).toHaveLength(2))
  expect(at(sent, 1).body).toEqual({ state: 'dropped' })
})

test('a suggestion says which session it is from, with the therapist’s own words', async () => {
  stubHub(
    [],
    [
      homework('h1', 'Try writing down one thing each evening', {
        state: 'proposed',
        origin: 'therapist',
        from_source_id: 's1',
        from_source_title: 'An invented session',
        from_segment_id: 'g4',
        from_quote: 'You could try writing down one thing each evening.',
      }),
      homework('h2', 'Message Dana on Thursday', {
        state: 'proposed',
        origin: 'intention',
        from_source_id: 's1',
        from_source_title: 'An invented session',
      }),
    ],
  )
  show()

  const suggested = within(await screen.findByRole('list', { name: 'Suggested homework' })).getAllByRole('listitem')
  const first = within(at(suggested, 0))
  expect(first.getByText('Therapist')).toBeInTheDocument()
  expect(first.getByText('You could try writing down one thing each evening.')).toBeInTheDocument()
  expect(first.getByRole('link', { name: 'An invented session' })).toHaveAttribute('href', '/sources/s1#segment-g4')
  // What the owner said they would do has no quote of its own: its words are the item.
  const second = within(at(suggested, 1))
  expect(second.queryByText('Therapist')).toBeNull()
  expect(second.getByRole('link', { name: 'An invented session' })).toHaveAttribute('href', '/sources/s1')
})

test('nothing on the page says that homework is late', async () => {
  stubHub([], [homework('h1', 'An old thing', { due_on: '2020-01-01' })])
  show()
  await screen.findByText('An old thing')
  expect(document.body.textContent).not.toMatch(/late|overdue|missed/i)
})

test('home words a due appointment in this device’s time', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => {
      const cards = [
        { kind: 'due', title: 'Therapy', at: AHEAD, href: '/therapy' },
        { kind: 'due', title: 'For therapy', detail: 'Call Ruth on Sunday', href: '/therapy' },
      ]
      const body = { ljos: { state: 'listening', glow: 0.2 }, cards }
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  render(
    <MemoryRouter>
      <HomePage />
    </MemoryRouter>,
  )
  const therapy = await screen.findByRole('link', { name: /^Therapy/ })
  expect(therapy).toHaveAttribute('href', '/therapy')
  expect(therapy).toHaveTextContent(formatWhen(AHEAD))
  expect(screen.getByRole('link', { name: /For therapy/ })).toHaveTextContent('Call Ruth on Sunday')
})
