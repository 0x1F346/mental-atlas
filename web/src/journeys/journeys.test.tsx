import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { Journey } from '../api/client'
import ForTherapy from './ForTherapy'
import JourneyPage from './JourneyPage'
import JourneysPage from './JourneysPage'
import { phoneLink } from '../plan/number'
import { localInput } from './labels'

afterEach(async () => {
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
})

const STANDING = 'I have talked this plan, and what I currently take, through with my therapist and with my prescriber.'

export function journey(more: Partial<Journey> = {}): Journey {
  return {
    id: 'j1',
    title: 'An invented weekend',
    planned_for: null,
    stage: 'preparing',
    intention: '',
    setting: '',
    sitter_name: '',
    sitter_contact: '',
    without_sitter: false,
    checklist: [{ id: 'clinicians', text: STANDING, done: false, standing: true }],
    grounding_notes: '',
    playlist_url: null,
    started_at: null,
    ended_at: null,
    follow_up: false,
    for_therapy: 0,
    entries: [],
    ...more,
  }
}

interface Sent {
  method: string
  path: string
  body: unknown
}

type Answer = (sent: Sent) => { status: number; body: unknown } | undefined

/** Answer the journey routes from `current`, and keep every request. */
export function stub(current: { journey: Journey }, answer: Answer = () => undefined) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      const json = { 'content-type': 'application/json' }
      const body = request.method === 'GET' || request.method === 'DELETE' ? null : await request.json().catch(() => null)
      const one = { method: request.method, path, body }
      sent.push(one)
      const given = answer(one)
      if (given) return new Response(JSON.stringify(given.body), { status: given.status, headers: json })
      if (request.method === 'DELETE') return new Response(null, { status: 204 })
      if (path === '/journeys' && request.method === 'GET') return new Response(JSON.stringify({ journeys: [current.journey] }), { status: 200, headers: json })
      if (request.method === 'PATCH' && path === `/journeys/${current.journey.id}`) {
        current.journey = { ...current.journey, ...(body as Partial<Journey>) }
      }
      return new Response(JSON.stringify(current.journey), { status: request.method === 'POST' ? 201 : 200, headers: json })
    }),
  )
  return sent
}

function show(at = '/journeys/j1') {
  return render(
    <MemoryRouter initialEntries={[at]}>
      <Routes>
        <Route path="/journeys" element={<JourneysPage />} />
        <Route path="/journeys/:journeyId" element={<JourneyPage />} />
        <Route path="/journeys/:journeyId/session" element={<p>The session screen</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

const changes = (sent: Sent[]) => sent.filter((request) => request.method !== 'GET')

test('a phone number becomes a link to call, and anything else does not', () => {
  expect(phoneLink('+354 555 0100')).toBe('tel:+3545550100')
  expect(phoneLink('(555) 010-0100')).toBe('tel:5550100100')
  expect(phoneLink('the flat upstairs')).toBeNull()
  expect(phoneLink('')).toBeNull()
  expect(localInput(null)).toBe('')
})

test('the list says what the page is for, and a new journey opens for preparing', async () => {
  const sent = stub({ journey: journey() })
  show('/journeys')
  expect(await screen.findByRole('link', { name: 'An invented weekend' })).toHaveAttribute('href', '/journeys/j1')
  expect(screen.getByText(/It gives no\s+advice on the session itself/)).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('A name for it'), { target: { value: 'Another' } })
  fireEvent.click(screen.getByRole('button', { name: 'Start preparing' }))
  await waitFor(() => expect(changes(sent)).toEqual([{ method: 'POST', path: '/journeys', body: { title: 'Another' } }]))
  expect(await screen.findByRole('heading', { level: 1, name: 'An invented weekend' })).toBeInTheDocument()
})

test('the standing item is on the checklist and cannot be removed; others can be added and ticked', async () => {
  const sent = stub({ journey: journey({ checklist: [...journey().checklist, { id: 'a1', text: 'Water by the bed', done: false, standing: false }] }) })
  show()
  expect(await screen.findByRole('checkbox', { name: STANDING })).not.toBeChecked()
  expect(screen.getAllByRole('button', { name: /^Remove:/ })).toHaveLength(1)
  fireEvent.click(screen.getByRole('checkbox', { name: STANDING }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect((changes(sent)[0]?.body as { checklist: { id: string; done: boolean }[] }).checklist.map((item) => [item.id, item.done])).toEqual([
    ['clinicians', true],
    ['a1', false],
  ])
  fireEvent.change(screen.getByPlaceholderText('Something else to do first'), { target: { value: 'Phone off' } })
  fireEvent.click(screen.getByRole('button', { name: 'Add' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(2))
  expect((changes(sent)[1]?.body as { checklist: { text: string }[] }).checklist.at(-1)?.text).toBe('Phone off')
})

test('what was prepared is saved as written', async () => {
  const sent = stub({ journey: journey() })
  show()
  fireEvent.change(await screen.findByLabelText('Intention'), { target: { value: 'An invented intention.' } })
  fireEvent.change(screen.getByLabelText('Their name'), { target: { value: 'Invented Sitter' } })
  fireEvent.change(screen.getByLabelText('How to reach them'), { target: { value: '+354 555 0100' } })
  fireEvent.change(screen.getByLabelText('Grounding notes'), { target: { value: 'Feet on the floor.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('Saved.')).toBeInTheDocument()
  expect(changes(sent)[0]?.body).toMatchObject({
    intention: 'An invented intention.',
    sitter_name: 'Invented Sitter',
    sitter_contact: '+354 555 0100',
    grounding_notes: 'Feet on the floor.',
    planned_for: null,
  })
})

test('with no sitter it is not marked ready until the owner says they go ahead without one', async () => {
  const current = { journey: journey() }
  const sent = stub(current, (one) => {
    const body = one.body as { stage?: string; without_sitter?: boolean } | null
    if (one.method === 'PATCH' && body?.stage === 'ready' && !body.without_sitter) {
      return { status: 409, body: { error: { code: 'sitter_required', message: 'Record who sits with you and how to reach them, or say that you go ahead without a sitter.' } } }
    }
    if (one.method === 'PATCH' && body?.without_sitter) {
      current.journey = { ...current.journey, stage: 'ready', without_sitter: true }
      return { status: 200, body: current.journey }
    }
    return undefined
  })
  show()
  expect(await screen.findByText(/No sitter is recorded yet/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Mark it ready without a sitter' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Mark it ready' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Record who sits with you')
  const override = screen.getByRole('button', { name: 'Mark it ready without a sitter' })
  expect(override).toBeDisabled()
  fireEvent.click(screen.getByRole('checkbox', { name: /I am going ahead with no sitter\s+recorded/ }))
  fireEvent.click(override)
  expect(await screen.findByText('Marked ready with no sitter recorded, by your own decision.')).toBeInTheDocument()
  expect(changes(sent).at(-1)?.body).toMatchObject({ stage: 'ready', without_sitter: true })
})

test('beginning takes what was written with it, saved or not', async () => {
  const ready = journey({ stage: 'ready', sitter_name: 'Invented Sitter', sitter_contact: '+354 555 0100', grounding_notes: 'Breathe.' })
  const sent = stub({ journey: ready })
  show()
  fireEvent.change(await screen.findByLabelText('Grounding notes'), { target: { value: 'Feet on the floor.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Begin the session' }))
  fireEvent.click(screen.getByRole('button', { name: 'Yes, begin now' }))
  expect(await screen.findByText('The session screen')).toBeInTheDocument()
  expect(changes(sent)).toHaveLength(1)
  expect(changes(sent)[0]).toMatchObject({
    method: 'PATCH',
    path: '/journeys/j1',
    body: { stage: 'in_session', grounding_notes: 'Feet on the floor.', sitter_name: 'Invented Sitter' },
  })
})

test('a note while preparing is kept as an entry', async () => {
  const sent = stub({ journey: journey() })
  show()
  fireEvent.change(await screen.findByRole('textbox', { name: 'A note while preparing' }), { target: { value: 'An invented line.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Keep this note' }))
  await waitFor(() => expect(changes(sent)).toEqual([{ method: 'POST', path: '/journeys/j1/entries', body: { text: 'An invented line.' } }]))
})

test('a journey in session opens the session screen and nothing else', async () => {
  stub({ journey: journey({ stage: 'in_session', started_at: '2027-03-01T10:00:00Z' }) })
  show()
  expect(await screen.findByText('The session screen')).toBeInTheDocument()
})

const AFTER = {
  stage: 'integrating' as const,
  started_at: '2027-03-01T10:00:00Z',
  ended_at: '2027-03-01T16:00:00Z',
  sitter_name: 'Invented Sitter',
  intention: 'An invented intention.',
  entries: [
    { id: 'e1', phase: 'preparation' as const, source_id: 's1', source_kind: 'note', source_status: 'ready', created_at: '2027-02-27T10:00:00Z', for_therapy: false },
    { id: 'e2', phase: 'session' as const, source_id: 's2', source_kind: 'voice_note', source_status: 'ready', created_at: '2027-03-01T12:00:00Z', for_therapy: false },
  ],
}

test('in the days after, a note is written, one is marked for therapy, and Ljós is asked in only by choice', async () => {
  const sent = stub({ journey: journey(AFTER) })
  show()
  expect(await screen.findByText('An invented intention.')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'A voice note' })).toHaveAttribute('href', '/sources/s2')
  // Ljós is off until the owner turns him on, and the page says what he would be told.
  const ask = screen.getByRole('checkbox', { name: 'Let Ljós ask how the days since have been' })
  expect(ask).not.toBeChecked()
  expect(screen.getByText(/not its name, not your intention, not your notes/)).toBeInTheDocument()
  fireEvent.click(ask)
  await waitFor(() => expect(changes(sent)).toEqual([{ method: 'PATCH', path: '/journeys/j1', body: { follow_up: true } }]))

  fireEvent.click(screen.getAllByRole('checkbox', { name: 'Bring this to therapy' })[1] as HTMLElement)
  await waitFor(() => expect(changes(sent)[1]).toEqual({ method: 'PATCH', path: '/journeys/j1/entries/e2', body: { for_therapy: true } }))

  fireEvent.change(screen.getByRole('textbox', { name: 'A note on the days after' }), { target: { value: 'An invented line.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Keep this note' }))
  await waitFor(() => expect(changes(sent)[2]).toEqual({ method: 'POST', path: '/journeys/j1/entries', body: { text: 'An invented line.' } }))

  fireEvent.click(screen.getByRole('button', { name: 'Close this journey' }))
  await waitFor(() => expect(changes(sent)[3]?.body).toEqual({ stage: 'closed' }))
  expect(await screen.findByRole('button', { name: 'Open it again' })).toBeInTheDocument()
  // Closed: nothing more is written, and Ljós is not offered.
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  expect(screen.queryByRole('checkbox', { name: /Ljós/ })).not.toBeInTheDocument()
})

test('the therapy page names a journey with notes marked to bring, and nothing otherwise', async () => {
  stub({ journey: journey({ ...AFTER, for_therapy: 2 }) })
  const first = render(
    <MemoryRouter>
      <ForTherapy />
    </MemoryRouter>,
  )
  expect(await screen.findByRole('link', { name: 'An invented weekend' })).toHaveAttribute('href', '/journeys/j1')
  expect(screen.getByText(/2 notes you marked to bring/)).toBeInTheDocument()
  first.unmount()
  stub({ journey: journey(AFTER) })
  const { container } = render(
    <MemoryRouter>
      <ForTherapy />
    </MemoryRouter>,
  )
  await new Promise((done) => setTimeout(done, 20))
  expect(container).toBeEmptyDOMElement()
})
