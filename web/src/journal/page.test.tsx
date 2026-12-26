import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import RecordingProvider from '../recording/RecordingProvider'
import EntryPage from './EntryPage'
import JournalPage from './JournalPage'

afterEach(() => {
  vi.unstubAllGlobals()
})

const PAGE = {
  id: 'e9',
  way: 'page',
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
  page_status: 'waiting',
  page_url: null,
  page_error: null,
}
const LINK = 'https://storage.invalid/page'

type Call = { method: string; url: string; body: unknown }

/** The API and object storage. `entry` is what the journal says the entry is now. */
function stubNetwork(entry: () => object, failUpload = false) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request | string, init?: RequestInit) => {
      const json = { 'content-type': 'application/json' }
      if (typeof input === 'string') {
        // The signed link to object storage.
        calls.push({ method: init?.method ?? 'GET', url: input, body: init?.body })
        return new Response(null, { status: failUpload ? 500 : 200 })
      }
      const path = new URL(input.url).pathname.replace('/api/v1', '')
      const body = input.method === 'POST' || input.method === 'PUT' ? await input.json().catch(() => null) : null
      calls.push({ method: input.method, url: path, body })
      if (input.method === 'DELETE') return new Response(null, { status: 204 })
      if (path === '/journal')
        return new Response(
          JSON.stringify({
            ...PAGE,
            upload: { url: 'https://storage.invalid/put', method: 'PUT', headers: { 'Content-Type': 'image/jpeg' } },
          }),
          { status: 201, headers: json },
        )
      return new Response(JSON.stringify(entry()), { headers: json })
    }),
  )
  return calls
}

function renderJournal() {
  render(
    <MemoryRouter initialEntries={['/journal']}>
      <Routes>
        <Route path="/journal" element={<RecordingProvider><JournalPage /></RecordingProvider>} />
        <Route path="/journal/:entryId" element={<p>The entry page</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

const made = (calls: Call[]) => calls.filter((call) => call.method !== 'GET').map((call) => `${call.method} ${call.url}`)
const photo = () => new File(['an invented picture'], 'page.jpg', { type: 'image/jpeg' })

test('a chosen picture is sent to storage and then to be read', async () => {
  const calls = stubNetwork(() => ({ entries: [], prompt: null }))
  renderJournal()
  fireEvent.change(screen.getByLabelText('A picture of a page'), { target: { files: [photo()] } })
  expect(await screen.findByText('The entry page')).toBeInTheDocument()
  expect(made(calls)).toEqual(['POST /journal', 'PUT https://storage.invalid/put', 'POST /journal/e9/read'])
  expect(calls.find((call) => call.method === 'POST')?.body).toEqual({
    way: 'page',
    body: '',
    content_type: 'image/jpeg',
  })
  expect(calls.find((call) => call.method === 'PUT')?.body).toBeInstanceOf(Blob)
})

test('a picture that does not arrive leaves no draft behind', async () => {
  const calls = stubNetwork(() => ({ entries: [], prompt: null }), true)
  renderJournal()
  fireEvent.change(screen.getByLabelText('A picture of a page'), { target: { files: [photo()] } })
  expect(await screen.findByRole('alert')).toHaveTextContent('That could not be added.')
  expect(made(calls).at(-1)).toBe('DELETE /journal/e9')
  expect(screen.getByRole('button', { name: 'Photograph a page' })).toBeEnabled()
})

function renderEntry() {
  render(
    <MemoryRouter initialEntries={['/journal/e9']}>
      <Routes>
        <Route path="/journal" element={<p>The journal list</p>} />
        <Route path="/journal/:entryId" element={<EntryPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

test('while the page is being read there is nothing to edit or send', async () => {
  stubNetwork(() => ({ ...PAGE, page_status: 'reading', page_url: LINK }))
  renderEntry()
  expect(await screen.findByRole('status')).toHaveTextContent('Reading the page…')
  expect(screen.getByAltText('The page you photographed')).toHaveAttribute('src', LINK)
  expect(screen.queryByLabelText('Your entry')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Done' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(await screen.findByText('The journal list')).toBeInTheDocument()
})

test('the reading is shown beside the page for the owner to check', async () => {
  stubNetwork(() => ({ ...PAGE, page_status: 'read', page_url: LINK, body: 'An invented line with a [?] in it.' }))
  renderEntry()
  expect(await screen.findByLabelText('Your entry')).toHaveValue('An invented line with a [?] in it.')
  expect(screen.getByAltText('The page you photographed')).toHaveAttribute('src', LINK)
  expect(screen.getByText(/Check it against the picture/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Done' })).toBeEnabled()
})

test('a page that could not be read can be typed or read again', async () => {
  let entry: object = { ...PAGE, page_status: 'failed', page_url: LINK, page_error: 'page_unreadable' }
  const calls = stubNetwork(() => entry)
  renderEntry()
  expect(await screen.findByText(/The page could not be read/)).toBeInTheDocument()
  expect(screen.getByLabelText('Your entry')).toHaveValue('')
  entry = { ...PAGE, page_status: 'reading', page_url: LINK }
  fireEvent.click(screen.getByRole('button', { name: 'try reading it again' }))
  await waitFor(() => expect(calls.some((call) => call.url === '/journal/e9/read')).toBe(true))
  expect(await screen.findByText(/Reading the page…/)).toBeInTheDocument()
})
