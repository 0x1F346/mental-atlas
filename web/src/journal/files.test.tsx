import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import RecordingProvider from '../recording/RecordingProvider'
import JournalPage from './JournalPage'

afterEach(() => {
  vi.unstubAllGlobals()
})

type Call = { method: string; url: string; body: unknown }

function stubNetwork() {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request | string, init?: RequestInit) => {
      const json = { 'content-type': 'application/json' }
      if (typeof input === 'string') {
        calls.push({ method: init?.method ?? 'GET', url: input, body: init?.body })
        return new Response(null, { status: 200 })
      }
      const path = new URL(input.url).pathname.replace('/api/v1', '')
      const body = input.method === 'POST' ? await input.json().catch(() => null) : null
      if (input.method !== 'GET') calls.push({ method: input.method, url: path, body })
      if (input.method === 'GET') return new Response(JSON.stringify({ entries: [], prompt: null }), { headers: json })
      if (path === '/sources')
        return new Response(
          JSON.stringify({
            source: { id: 's1' },
            upload: { url: 'https://storage.invalid/put', method: 'PUT', headers: { 'Content-Type': 'audio/mp4' } },
          }),
          { status: 201, headers: json },
        )
      if (path === '/sources/s1/complete') return new Response(JSON.stringify({ id: 's1' }), { headers: json })
      return new Response(JSON.stringify({ id: 'e9' }), { status: 201, headers: json })
    }),
  )
  return calls
}

async function renderJournal() {
  render(
    <MemoryRouter initialEntries={['/journal']}>
      <Routes>
        <Route path="/journal" element={<RecordingProvider><JournalPage /></RecordingProvider>} />
        <Route path="/journal/:entryId" element={<p>The entry page</p>} />
      </Routes>
    </MemoryRouter>,
  )
  await screen.findByRole('button', { name: 'Write' })
  return screen.getByRole('main')
}

function drop(target: HTMLElement, file: File) {
  const dataTransfer = { files: [file], types: ['Files'] }
  fireEvent.dragEnter(target, { dataTransfer })
  expect(screen.getByText('Drop it to add it to the journal')).toBeInTheDocument()
  fireEvent.drop(target, { dataTransfer })
  expect(screen.queryByText('Drop it to add it to the journal')).not.toBeInTheDocument()
}

test('a dropped text file becomes a draft with its words, to look over and send', async () => {
  const calls = stubNetwork()
  drop(await renderJournal(), new File(['An invented entry.'], 'monday evening.txt', { type: 'text/plain' }))
  expect(await screen.findByText('The entry page')).toBeInTheDocument()
  expect(calls).toEqual([
    { method: 'POST', url: '/journal', body: { way: 'file', body: 'An invented entry.', title: 'monday evening' } },
  ])
})

test('a dropped recording goes through the voice note path and into the journal', async () => {
  const calls = stubNetwork()
  drop(await renderJournal(), new File(['invented sound'], 'walk.m4a', { type: 'audio/mp4' }))
  expect(await screen.findByText('The entry page')).toBeInTheDocument()
  expect(calls.map((call) => `${call.method} ${call.url}`)).toEqual([
    'POST /sources',
    'PUT https://storage.invalid/put',
    'POST /sources/s1/complete',
    'POST /journal',
  ])
  expect(calls[0]?.body).toMatchObject({ kind: 'voice_note', title: 'walk', content_type: 'audio/mp4' })
  expect(calls[3]?.body).toEqual({ way: 'file', body: '', source_id: 's1' })
})

test('a file the journal cannot take is refused in words, and nothing is sent', async () => {
  const calls = stubNetwork()
  const main = await renderJournal()
  drop(main, new File(['%PDF'], 'scan.pdf', { type: 'application/pdf' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('That kind of file cannot be added here.')
  drop(main, new File(['   '], 'empty.txt', { type: 'text/plain' }))
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('That file is empty.'))
  expect(calls).toEqual([])
})

test('the same file can be chosen with a button instead of dropped', async () => {
  const calls = stubNetwork()
  await renderJournal()
  const file = new File(['An invented entry.'], 'notes.md', { type: '' })
  fireEvent.change(screen.getByLabelText('A file to add'), { target: { files: [file] } })
  expect(await screen.findByText('The entry page')).toBeInTheDocument()
  expect(calls[0]?.body).toEqual({ way: 'file', body: 'An invented entry.', title: 'notes' })
})

test('something dragged that is not a file is left alone', async () => {
  stubNetwork()
  const main = await renderJournal()
  fireEvent.dragEnter(main, { dataTransfer: { files: [], types: ['text/plain'] } })
  expect(screen.queryByText('Drop it to add it to the journal')).not.toBeInTheDocument()
})
