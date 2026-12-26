import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import { AskContext, type Subject } from './ask'
import AskLjos from './AskLjos'
import LjosDock from './LjosDock'

const OPEN = { id: 'c7', started_at: '2026-03-02T18:00:00Z', ended_at: null, state: 'listening', stance: 'mirror' }

afterEach(() => vi.unstubAllGlobals())

/** Answers the conversation routes, and keeps what each message was sent with. With
 * `ended`, the conversation that was open turns out to have ended. */
function stub(ended = false) {
  let first = ended
  const sent: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      if (request.method === 'POST') {
        sent.push(await request.json())
        return new Response('', { status: 200, headers: { 'content-type': 'application/x-ndjson' } })
      }
      if (request.method === 'GET' && path === '/conversations') {
        return Response.json(first || !ended ? [OPEN] : [])
      }
      if (path === '/conversations/c7' && ended) {
        first = false
        return Response.json({ ...OPEN, ended_at: '2026-03-02T19:00:00Z', turns: [] })
      }
      return Response.json(path === '/conversations/c7' ? { ...OPEN, turns: [] } : {})
    }),
  )
  return sent
}

/** A card with the button, and Ljós in the corner, as the app puts them together. */
function Page() {
  const [open, setOpen] = useState(false)
  const [subject, setSubject] = useState<Subject | null>(null)
  return (
    <MemoryRouter>
      <AskContext
        value={(about) => {
          setSubject(about)
          setOpen(true)
        }}
      >
        <AskLjos kind="node" id="n1" name="dread" />
      </AskContext>
      <LjosDock home={null} open={open} onOpen={setOpen} subject={subject} onSubjectOff={() => setSubject(null)} />
    </MemoryRouter>
  )
}

async function write(text: string) {
  const box = await screen.findByLabelText('Write to Ljós')
  fireEvent.change(box, { target: { value: text } })
  fireEvent.keyDown(box, { key: 'Enter' })
}

test('asking from a card opens the window on it, and every message carries it until it is taken off', async () => {
  const sent = stub()
  render(<Page />)
  fireEvent.click(screen.getByRole('button', { name: 'Ask Ljós about this' }))
  const off = await screen.findByRole('button', { name: 'Stop asking about dread' })
  await write('What is this?')
  await waitFor(() => expect(sent).toEqual([{ text: 'What is this?', about: { kind: 'node', id: 'n1' } }]))

  fireEvent.click(off)
  expect(screen.queryByText('About')).toBeNull()
  await waitFor(() => expect(screen.getByLabelText('Write to Ljós')).toHaveValue(''))
  await write('And now?')
  await waitFor(() => expect(sent[1]).toEqual({ text: 'And now?' }))
})

test('asking after the conversation ended begins a new one, with the box ready', async () => {
  stub(true)
  render(<Page />)
  fireEvent.click(screen.getByRole('button', { name: 'Talk with Ljós' }))
  expect(await screen.findByText(/This conversation has ended/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Ask Ljós about this' }))
  expect(await screen.findByRole('button', { name: 'Stop asking about dread' })).toBeInTheDocument()
  expect(screen.getByLabelText('Write to Ljós')).toHaveFocus()
})

test('where he is not in the corner the button is not there', () => {
  render(<AskLjos kind="node" id="n1" name="dread" />)
  expect(screen.queryByRole('button')).toBeNull()
})
