import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useState } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import RecordingProvider from '../recording/RecordingProvider'
import Over from '../shell/Over'
import EntryPage from './EntryPage'
import JournalPage from './JournalPage'
import { RETRY_DELAY_MS, SAVE_DELAY_MS } from './useAutosave'

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const DRAFT = {
  id: 'e1',
  way: 'written',
  title: null,
  occurred_at: '2026-03-02T18:00:00Z',
  created_at: '2026-03-02T18:00:00Z',
  updated_at: '2026-03-02T18:00:00Z',
  finished_at: null,
  source_id: null,
  source_kind: null,
  source_status: null,
  excerpt: '',
  prompt: null,
  body: '',
}
const SENT = { ...DRAFT, finished_at: '2026-03-02T18:05:00Z', source_id: 's1', source_kind: 'journal' }

type Call = { method: string; path: string; body: unknown; keepalive: boolean }

/** Answer journal requests from `answer`; keep every call that was made. */
function stubApi(answer: (call: Call) => { status?: number; body?: unknown }) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const call = {
        method: request.method,
        path: new URL(request.url).pathname.replace('/api/v1', ''),
        body: request.method === 'GET' || request.method === 'DELETE' ? null : await request.json().catch(() => null),
        keepalive: request.keepalive,
      }
      calls.push(call)
      const { status = 200, body } = answer(call)
      if (status === 204) return new Response(null, { status })
      const failed = { error: { code: 'internal', message: 'Something went wrong.' } }
      return new Response(JSON.stringify(status < 400 ? body : failed), {
        status,
        headers: { 'content-type': 'application/json' },
      })
    }),
  )
  return calls
}

function renderEntry() {
  render(
    <MemoryRouter initialEntries={['/journal/e1']}>
      <Routes>
        <Route path="/journal" element={<p>The journal list</p>} />
        <Route path="/journal/:entryId" element={<EntryPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

const saves = (calls: Call[]) => calls.filter((call) => call.method === 'PUT')

test('the list shows drafts apart from entries, each with where it stands', async () => {
  stubApi(() => ({
    body: {
      entries: [
        { ...DRAFT, excerpt: 'An invented beginning' },
        { ...SENT, id: 'e2', title: 'Monday', source_status: 'needs_review' },
        { ...SENT, id: 'e3', excerpt: 'An older one', source_status: 'ready' },
      ],
      prompt: null,
    },
  }))
  render(
    <MemoryRouter>
      <RecordingProvider>
        <JournalPage />
      </RecordingProvider>
    </MemoryRouter>,
  )
  const draft = await screen.findByRole('link', { name: /An invented beginning/ })
  expect(draft).toHaveAttribute('href', '/journal/e1')
  expect(draft).toHaveTextContent('Draft')
  expect(screen.getByRole('link', { name: /Monday/ })).toHaveTextContent('Waiting for you in Review')
  expect(screen.getByRole('link', { name: /An older one/ })).toHaveTextContent('In the atlas')
  expect(screen.getByRole('heading', { name: 'Drafts' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Entries' })).toBeInTheDocument()
})

test('an empty journal offers the ways to add and counts nothing', async () => {
  stubApi(() => ({ body: { entries: [], prompt: null } }))
  render(
    <MemoryRouter>
      <RecordingProvider>
        <JournalPage />
      </RecordingProvider>
    </MemoryRouter>,
  )
  await screen.findByRole('button', { name: 'Write' })
  expect(screen.queryByText(/Nothing written/)).toBeNull()
  expect(screen.queryByText(/streak|days in a row|\d+ entries/i)).toBeNull()
})

test('Write starts a draft and opens it', async () => {
  const calls = stubApi((call) => (call.method === 'POST' ? { status: 201, body: DRAFT } : { body: { entries: [], prompt: null } }))
  render(
    <MemoryRouter initialEntries={['/journal']}>
      <Routes>
        <Route path="/journal" element={<RecordingProvider><JournalPage /></RecordingProvider>} />
        <Route path="/journal/:entryId" element={<p>The editor</p>} />
      </Routes>
    </MemoryRouter>,
  )
  fireEvent.click(await screen.findByRole('button', { name: 'Write' }))
  expect(await screen.findByText('The editor')).toBeInTheDocument()
  expect(calls.find((call) => call.method === 'POST')?.body).toEqual({ way: 'written', body: '' })
})

test('a draft is saved a moment after the last keystroke, once', async () => {
  const calls = stubApi(() => ({ body: DRAFT }))
  renderEntry()
  const text = await screen.findByLabelText('Your entry')
  vi.useFakeTimers()
  fireEvent.change(text, { target: { value: 'I felt' } })
  fireEvent.change(text, { target: { value: 'I felt dread' } })
  expect(screen.getByRole('status')).toHaveTextContent('Saving…')
  expect(saves(calls)).toHaveLength(0)
  await act(() => vi.advanceTimersByTimeAsync(SAVE_DELAY_MS))
  expect(saves(calls)).toHaveLength(1)
  // The date is left out until the owner changes it.
  expect(saves(calls)[0]?.body).toEqual({ body: 'I felt dread', title: '' })
  expect(screen.getByRole('status')).toHaveTextContent('Saved')
})

test('a date changed and then changed back is sent both times', async () => {
  const calls = stubApi(() => ({ body: DRAFT }))
  renderEntry()
  const date = await screen.findByLabelText('The day it is about')
  const first = (date as HTMLInputElement).value
  vi.useFakeTimers()
  fireEvent.change(date, { target: { value: '2026-02-20' } })
  await act(() => vi.advanceTimersByTimeAsync(SAVE_DELAY_MS))
  expect(saves(calls)[0]?.body).toMatchObject({ occurred_at: new Date('2026-02-20T12:00:00').toISOString() })
  // Back to the day the entry had when the page opened: the server must hear of it.
  fireEvent.change(date, { target: { value: first } })
  await act(() => vi.advanceTimersByTimeAsync(SAVE_DELAY_MS))
  expect(saves(calls)).toHaveLength(2)
  expect(saves(calls)[1]?.body).toMatchObject({ occurred_at: new Date(`${first}T12:00:00`).toISOString() })
})

test('what is unsaved when the tab closes is sent so that the browser finishes it', async () => {
  const calls = stubApi(() => ({ body: DRAFT }))
  renderEntry()
  const text = await screen.findByLabelText('Your entry')
  fireEvent.change(text, { target: { value: 'The last line' } })
  window.dispatchEvent(new Event('pagehide'))
  await waitFor(() => expect(saves(calls)).toHaveLength(1))
  expect(saves(calls)[0]).toMatchObject({ body: { body: 'The last line', title: '' }, keepalive: true })
})

test('a save made while the page stays open is an ordinary request', async () => {
  const calls = stubApi(() => ({ body: DRAFT }))
  renderEntry()
  const text = await screen.findByLabelText('Your entry')
  vi.useFakeTimers()
  fireEvent.change(text, { target: { value: 'A line' } })
  await act(() => vi.advanceTimersByTimeAsync(SAVE_DELAY_MS))
  expect(saves(calls)[0]?.keepalive).toBe(false)
})

test('a save that fails says so and is tried again', async () => {
  let fail = true
  const calls = stubApi((call) => (call.method === 'PUT' && fail ? { status: 500 } : { body: DRAFT }))
  renderEntry()
  const text = await screen.findByLabelText('Your entry')
  vi.useFakeTimers()
  fireEvent.change(text, { target: { value: 'Kept anyway' } })
  await act(() => vi.advanceTimersByTimeAsync(SAVE_DELAY_MS))
  expect(screen.getByRole('status')).toHaveTextContent('Not saved yet')
  expect(text).toHaveValue('Kept anyway')
  fail = false
  await act(() => vi.advanceTimersByTimeAsync(RETRY_DELAY_MS))
  expect(saves(calls)).toHaveLength(2)
  expect(saves(calls)[1]?.body).toEqual({ body: 'Kept anyway', title: '' })
  expect(screen.getByRole('status')).toHaveTextContent('Saved')
})

test('Done saves what is unsaved first, then sends the entry', async () => {
  const sent = { ...SENT, body: 'All of it', source_status: 'needs_review' }
  let finished = false
  const calls = stubApi((call) => {
    if (call.path.endsWith('/finish')) finished = true
    return { body: finished ? sent : DRAFT }
  })
  renderEntry()
  const done = await screen.findByRole('button', { name: 'Done' })
  expect(done).toBeDisabled()
  fireEvent.change(screen.getByLabelText('Your entry'), { target: { value: 'All of it' } })
  fireEvent.change(screen.getByLabelText('The day it is about'), { target: { value: '2026-02-27' } })
  fireEvent.click(done)
  const state = await screen.findByRole('link', { name: 'Waiting for you in Review' })
  expect(state).toHaveAttribute('href', '/review/s1')
  const order = calls.filter((call) => call.method !== 'GET').map((call) => call.method)
  expect(order.slice(0, 2)).toEqual(['PUT', 'POST'])
  expect(saves(calls)[0]?.body).toEqual({
    body: 'All of it',
    title: '',
    occurred_at: new Date('2026-02-27T12:00:00').toISOString(),
  })
  // The entry is now read, not edited.
  expect(screen.queryByLabelText('Your entry')).toBeNull()
  expect(screen.getByText('All of it')).toBeInTheDocument()
})

test('Done does not send an entry whose last words could not be saved', async () => {
  const calls = stubApi((call) => (call.method === 'PUT' ? { status: 500 } : { body: DRAFT }))
  renderEntry()
  fireEvent.change(await screen.findByLabelText('Your entry'), { target: { value: 'Not lost' } })
  fireEvent.click(screen.getByRole('button', { name: 'Done' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Your words are still here')
  expect(calls.some((call) => call.path.endsWith('/finish'))).toBe(false)
  expect(screen.getByLabelText('Your entry')).toHaveValue('Not lost')
})

test('a draft is discarded only after a second press', async () => {
  const calls = stubApi((call) => (call.method === 'DELETE' ? { status: 204 } : { body: DRAFT }))
  renderEntry()
  fireEvent.click(await screen.findByRole('button', { name: 'Discard' }))
  expect(calls.some((call) => call.method === 'DELETE')).toBe(false)
  fireEvent.click(screen.getByRole('button', { name: 'Yes, discard' }))
  expect(await screen.findByText('The journal list')).toBeInTheDocument()
  await waitFor(() => expect(calls.some((call) => call.method === 'DELETE')).toBe(true))
  expect(saves(calls)).toHaveLength(0)
})

test('an entry that is not there says so', async () => {
  stubApi(() => ({ status: 404 }))
  renderEntry()
  expect(await screen.findByRole('alert')).toHaveTextContent('could not be found')
})

const ASKED = 'What is taking up the most room in you today?'

test('Ljós offers one prompt, and writing from it starts a guided entry', async () => {
  const calls = stubApi((call) =>
    call.method === 'POST'
      ? { status: 201, body: { ...DRAFT, way: 'guided', prompt: ASKED } }
      : { body: { entries: [], prompt: { kind: 'open', text: ASKED } } },
  )
  render(
    <MemoryRouter initialEntries={['/journal']}>
      <Routes>
        <Route path="/journal" element={<RecordingProvider><JournalPage /></RecordingProvider>} />
        <Route path="/journal/:entryId" element={<p>The editor</p>} />
      </Routes>
    </MemoryRouter>,
  )
  const offer = await screen.findByRole('region', { name: 'A prompt from Ljós' })
  expect(offer).toHaveTextContent(ASKED)
  fireEvent.click(screen.getByRole('button', { name: 'Write from this' }))
  expect(await screen.findByText('The editor')).toBeInTheDocument()
  // The prompt itself is not sent: the server works it out.
  expect(calls.find((call) => call.method === 'POST')?.body).toEqual({ way: 'guided', body: '' })
})

test('with nothing offered there is no prompt card', async () => {
  stubApi(() => ({ body: { entries: [], prompt: null } }))
  render(
    <MemoryRouter>
      <RecordingProvider>
        <JournalPage />
      </RecordingProvider>
    </MemoryRouter>,
  )
  await screen.findByRole('button', { name: 'Write' })
  expect(screen.queryByRole('region', { name: 'A prompt from Ljós' })).toBeNull()
})

test('a guided entry shows the prompt as his, outside the text that is saved', async () => {
  const calls = stubApi(() => ({ body: { ...DRAFT, way: 'guided', prompt: ASKED } }))
  renderEntry()
  const text = await screen.findByLabelText('Your entry')
  expect(screen.getByText('Ljós asked')).toBeInTheDocument()
  expect(screen.getByText(ASKED)).toBeInTheDocument()
  expect(text).toHaveValue('')
  vi.useFakeTimers()
  fireEvent.change(text, { target: { value: 'Mostly the move.' } })
  await act(() => vi.advanceTimersByTimeAsync(SAVE_DELAY_MS))
  expect(saves(calls)[0]?.body).toEqual({ body: 'Mostly the move.', title: '' })
})

/** The editor as a page over the atlas, with its cross. */
function openOver(entry: object) {
  const calls = stubApi((call) => (call.method === 'DELETE' ? { status: 204 } : { body: entry }))
  const left = vi.fn()
  function Page() {
    const [open, setOpen] = useState(true)
    const go = () => {
      left()
      setOpen(false)
    }
    return open ? (
      <Over onClose={go} back={{ to: 'journal', go }}>
        <EntryPage />
      </Over>
    ) : null
  }
  render(
    <MemoryRouter initialEntries={['/journal/e1']}>
      <Routes>
        <Route path="/journal/:entryId" element={<Page />} />
      </Routes>
    </MemoryRouter>,
  )
  return { calls, left }
}

const deleted = (calls: Call[]) => calls.filter((call) => call.method === 'DELETE')

test('an entry with nothing in it is left without a question and is not kept', async () => {
  const { calls, left } = openOver(DRAFT)
  fireEvent.keyDown(await screen.findByLabelText('Your entry'), { key: 'Escape' })
  expect(left).toHaveBeenCalledOnce()
  expect(screen.queryByRole('alertdialog')).toBeNull()
  await waitFor(() => expect(deleted(calls)).toHaveLength(1))
})

test('leaving new words asks first: keep writing, save the draft, or discard it', async () => {
  const { calls, left } = openOver(DRAFT)
  const text = await screen.findByLabelText('Your entry')
  fireEvent.change(text, { target: { value: 'An invented line.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Back to journal' }))
  const ask = screen.getByRole('alertdialog', { name: 'Keep this entry as a draft?' })
  expect(within(ask).getByRole('button', { name: 'Save draft' })).toHaveFocus()
  fireEvent.click(within(ask).getByRole('button', { name: 'Keep writing' }))
  expect(left).not.toHaveBeenCalled()
  expect(text).toHaveValue('An invented line.')

  fireEvent.keyDown(text, { key: 'Escape' })
  // Escape in the question is the same as going on writing.
  fireEvent.keyDown(screen.getByRole('alertdialog'), { key: 'Escape' })
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(left).not.toHaveBeenCalled()

  fireEvent.keyDown(text, { key: 'Escape' })
  fireEvent.click(screen.getByRole('button', { name: 'Save draft' }))
  await waitFor(() => expect(left).toHaveBeenCalledOnce())
  expect(saves(calls).at(-1)?.body).toEqual({ body: 'An invented line.', title: '' })
  expect(deleted(calls)).toHaveLength(0)
})

test('discarding from the question deletes the draft', async () => {
  const { calls, left } = openOver(DRAFT)
  fireEvent.change(await screen.findByLabelText('Your entry'), { target: { value: 'An invented line.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Back to journal' }))
  fireEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Discard' }))
  await waitFor(() => expect(left).toHaveBeenCalledOnce())
  expect(deleted(calls)).toHaveLength(1)
})

test('a draft that was opened and not changed is left without a question, and kept', async () => {
  const { calls, left } = openOver({ ...DRAFT, body: 'An older line.' })
  await screen.findByLabelText('Your entry')
  fireEvent.click(screen.getByRole('button', { name: 'Back to journal' }))
  expect(left).toHaveBeenCalledOnce()
  await new Promise((done) => setTimeout(done, 5))
  expect(deleted(calls)).toHaveLength(0)
})
