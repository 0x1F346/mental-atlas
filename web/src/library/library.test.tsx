import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { Highlight, LibraryItem, Recommendation } from '../api/client'
import LibraryPage from './LibraryPage'
import Recommendations from './Recommendations'

afterEach(async () => {
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
})

function item(more: Partial<LibraryItem> = {}): LibraryItem {
  return {
    id: 'b1',
    kind: 'book',
    title: 'An Invented Book of Stillness',
    creator: 'A. N. Author',
    state: 'want',
    started_on: null,
    finished_on: null,
    why: 'A friend spoke of it.',
    highlight_count: 0,
    highlights: [],
    ...more,
  }
}

const HIGHLIGHT: Highlight = { id: 'h1', text: 'An invented passage about still water.', location: 'p. 41', note_source_id: 's7', created_at: '2026-03-02T10:00:00Z' }
const CITED = { id: 'n2', type: 'need', kind: null, name: 'rest', status: 'hypothesis', status_line: 'A guess', is_hypothesis: true, labels: {} }
const SUGGESTED: Recommendation = {
  id: 'r1',
  kind: 'book',
  title: 'The Invented Book of Rest',
  creator: 'B. Maker',
  reason: 'It is about rest, which you have named as a need.',
  cited: [CITED as Recommendation['cited'][number]],
  created_at: '2026-03-02T10:00:00Z',
}

interface Sent {
  method: string
  path: string
  body: unknown
}

interface World {
  items: LibraryItem[]
  recommendations: Recommendation[]
  outcome?: string | null
  suggesting?: boolean
}

function stub(world: World) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      const json = { 'content-type': 'application/json' }
      const body = request.method === 'GET' || request.method === 'DELETE' ? null : await request.json().catch(() => null)
      sent.push({ method: request.method, path, body })
      if (request.method === 'DELETE') return new Response(null, { status: 204 })
      let answer: unknown = world.items[0]
      let status = request.method === 'POST' ? 201 : 200
      if (path === '/library' && request.method === 'GET') answer = { items: world.items.map((one) => ({ ...one, highlights: [] })) }
      else if (path === '/recommendations' && request.method === 'GET') {
        answer = { recommendations: world.recommendations, suggesting: world.suggesting ?? false, last_outcome: world.outcome ?? null }
      } else if (path === '/recommendations') {
        answer = { queued: true }
        status = 202
        world.suggesting = false
        world.outcome = 'unchecked'
      } else if (path.startsWith('/recommendations/')) {
        answer = { state: (body as { action: string }).action === 'save' ? 'saved' : 'dismissed', library_item_id: null }
        status = 200
      } else if (path.endsWith('/highlights')) answer = { ...HIGHLIGHT, id: 'h2', text: (body as { text: string }).text, note_source_id: null }
      else if (request.method === 'PATCH') {
        world.items = [{ ...(world.items[0] as LibraryItem), ...(body as Partial<LibraryItem>) }]
        answer = world.items[0]
      }
      return new Response(JSON.stringify(answer), { status, headers: json })
    }),
  )
  return sent
}

function show() {
  return render(
    <MemoryRouter>
      <LibraryPage />
    </MemoryRouter>,
  )
}

const changes = (sent: Sent[]) => sent.filter((request) => request.method !== 'GET')

test('the library lists what is there with the owner’s reason, and takes something new', async () => {
  const sent = stub({ items: [item()], recommendations: [] })
  show()
  const list = await screen.findByRole('list', { name: 'Your library' })
  expect(within(list).getByText('An Invented Book of Stillness')).toBeInTheDocument()
  expect(within(list).getByText('A friend spoke of it.')).toBeInTheDocument()
  expect(screen.getByText(/Only what you write about\s+them enters your atlas/)).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Another Invented Title' } })
  fireEvent.change(screen.getByLabelText('What it is'), { target: { value: 'podcast' } })
  fireEvent.click(screen.getByRole('button', { name: 'Add to my library' }))
  await waitFor(() =>
    expect(changes(sent)).toEqual([
      { method: 'POST', path: '/library', body: { kind: 'podcast', title: 'Another Invented Title', creator: '', why: '', state: 'want' } },
    ]),
  )
})

test('where the owner is with an item is theirs to set, and nothing counts what was finished', async () => {
  const sent = stub({ items: [item()], recommendations: [] })
  show()
  fireEvent.change(await screen.findByLabelText('Where you are with An Invented Book of Stillness'), { target: { value: 'finished' } })
  await waitFor(() => expect(changes(sent)).toEqual([{ method: 'PATCH', path: '/library/b1', body: { state: 'finished' } }]))
  expect(screen.queryByText(/\d+ (finished|read|of)/i)).not.toBeInTheDocument()
})

test('a highlight is kept in the author’s words, and only the owner’s note is sent as theirs', async () => {
  const sent = stub({ items: [item({ highlight_count: 1, highlights: [HIGHLIGHT] })], recommendations: [] })
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Highlights' }))
  const kept = await screen.findByRole('list', { name: 'Highlights from An Invented Book of Stillness' })
  expect(within(kept).getByText('An invented passage about still water.')).toBeInTheDocument()
  expect(within(kept).getByRole('link', { name: 'Your note on it' })).toHaveAttribute('href', '/sources/s7')
  expect(screen.getByText(/never read into your atlas/)).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText(/A passage, in the author/), { target: { value: 'Another invented passage.' } })
  fireEvent.change(screen.getByLabelText(/What it made you think/), { target: { value: 'An invented thought of my own.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Keep this highlight' }))
  await waitFor(() =>
    expect(changes(sent)).toEqual([
      { method: 'POST', path: '/library/b1/highlights', body: { text: 'Another invented passage.', location: '', note: 'An invented thought of my own.' } },
    ]),
  )
  expect(await within(kept).findByText('Another invented passage.')).toBeInTheDocument()
  expect(within(kept).getByText(/No note of yours/)).toBeInTheDocument()
})

test('a suggestion says why it was suggested, with a guess labelled, and is saved or dismissed', async () => {
  const second = { ...SUGGESTED, id: 'r2', title: 'A Second Invented Title', reason: 'It looks at something that keeps coming up.' }
  const sent = stub({ items: [], recommendations: [SUGGESTED, second] })
  show()
  const list = await screen.findByRole('list', { name: 'Suggestions' })
  expect(within(list).getByText('It is about rest, which you have named as a need.')).toBeInTheDocument()
  const why = within(list).getByRole('list', { name: 'What prompted The Invented Book of Rest' })
  expect(within(why).getByRole('link', { name: 'rest' })).toHaveAttribute('href', '/atlas?node=n2')
  expect(within(why).getByText('A guess')).toBeInTheDocument()
  expect(screen.getByText(/These are suggestions, not advice/)).toBeInTheDocument()
  fireEvent.click(within(list).getByRole('button', { name: 'Save The Invented Book of Rest' }))
  await waitFor(() => expect(changes(sent)).toEqual([{ method: 'POST', path: '/recommendations/r1', body: { action: 'save' } }]))
  await waitFor(() => expect(within(list).queryByText('The Invented Book of Rest')).not.toBeInTheDocument())
  fireEvent.click(within(list).getByRole('button', { name: 'Dismiss A Second Invented Title' }))
  await waitFor(() => expect(changes(sent)[1]).toEqual({ method: 'POST', path: '/recommendations/r2', body: { action: 'dismiss' } }))
  await waitFor(() => expect(screen.queryByRole('list', { name: 'Suggestions' })).not.toBeInTheDocument())
})

test('asked for suggestions that could not be looked up, the page says none is shown', async () => {
  const sent = stub({ items: [], recommendations: [] })
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Suggest some' }))
  await waitFor(() => expect(changes(sent)).toEqual([{ method: 'POST', path: '/recommendations', body: null }]))
  expect(await screen.findByText(/A title that was not checked is never shown/, undefined, { timeout: 4000 })).toBeInTheDocument()
})

test('an answer from before the asking cannot stop the page from looking for what was asked for', async () => {
  // The first reading of the list is slow, and comes back only after "Suggest some".
  let letFirstThrough: () => void = () => undefined
  const firstMayAnswer = new Promise<void>((resolve) => {
    letFirstThrough = resolve
  })
  let reads = 0
  let asked = false
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const json = { 'content-type': 'application/json' }
      if (request.method === 'POST') {
        asked = true
        return new Response(JSON.stringify({ queued: true }), { status: 202, headers: json })
      }
      reads += 1
      const before = !asked
      if (reads === 1) await firstMayAnswer
      const body = before
        ? { recommendations: [], suggesting: false, last_outcome: null }
        : { recommendations: [SUGGESTED], suggesting: false, last_outcome: 'suggested' }
      return new Response(JSON.stringify(body), { status: 200, headers: json })
    }),
  )
  render(
    <MemoryRouter>
      <Recommendations onSaved={() => undefined} />
    </MemoryRouter>,
  )
  fireEvent.click(await screen.findByRole('button', { name: 'Suggest some' }))
  await waitFor(() => expect(asked).toBe(true))
  letFirstThrough()

  const list = await screen.findByRole('list', { name: 'Suggestions' }, { timeout: 4000 })
  expect(within(list).getByText('The Invented Book of Rest')).toBeInTheDocument()
})
