import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { Noted, NotedStatement } from '../api/client'
import NotedPage from './NotedPage'

const AT = '2026-03-02T18:00:00Z'
const DREAD: NotedStatement = {
  id: 's1',
  quote: 'I felt dread before the review',
  text: 'They felt dread before the review.',
  said_at: AT,
  source_id: 'src',
  conversation_id: 'c1',
  concepts: [
    { id: 'n1', name: 'dread', is_hypothesis: false },
    { id: 'n2', name: 'shame', is_hypothesis: true },
  ],
  note: 'Dread before a review.',
  verdict: null,
  verdict_origin: null,
  verdict_at: null,
}
const WAITING: Noted['notes'][number] = {
  id: 'k1',
  conversation_id: 'c1',
  span: 'I froze in the meeting',
  text: 'Froze in a meeting.',
  created_at: AT,
  played_back: true,
  verdict: 'confirmed',
}

type Sent = { key: string; body: unknown }

function stub(doc: () => Noted, job: { status: string } | null = null) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const key = `${request.method} ${new URL(request.url).pathname.replace('/api/v1', '')}`
      const body = request.method === 'POST' ? await request.clone().json().catch(() => null) : null
      sent.push({ key, body })
      let answer: unknown = doc()
      let status = 200
      if (key.endsWith('/review')) {
        answer = { verdict: (body as { verdict: string }).verdict, job: job ? { id: 'j1', error: null, ...job } : null }
      } else if (key.startsWith('GET /jobs/')) answer = { id: 'j1', status: 'succeeded', error: null }
      else if (key.endsWith('/dismiss')) status = 204
      return new Response(status === 204 ? null : JSON.stringify(answer), {
        status,
        headers: { 'content-type': 'application/json' },
      })
    }),
  )
  return sent
}

function show() {
  render(
    <MemoryRouter>
      <NotedPage />
    </MemoryRouter>,
  )
}

afterEach(() => vi.unstubAllGlobals())

test('lists what is in the atlas with the exact words, how they were understood and where they sit', async () => {
  stub(() => ({ statements: [DREAD], notes: [] }))
  show()
  const list = await screen.findByRole('region', { name: 'In your atlas' })
  expect(within(list).getByText('“I felt dread before the review”')).toBeInTheDocument()
  expect(within(list).getByText('Understood as: They felt dread before the review.')).toBeInTheDocument()
  expect(within(list).getByText('Ljós noted: Dread before a review.')).toBeInTheDocument()
  expect(within(list).getByRole('link', { name: 'dread' })).toHaveAttribute('href', '/atlas?node=n1')
  // A hypothesis always shows its label.
  expect(within(list).getByText(/shame/).parentElement).toHaveTextContent('shame (a guess)')
  expect(within(list).getByRole('link', { name: 'The conversation' })).toHaveAttribute('href', '/talk/c1')
  expect(screen.queryByRole('region', { name: 'Noticed, not in your atlas yet' })).toBeNull()
})

test('what he noticed that is not in the atlas yet is shown too, and can be dismissed', async () => {
  let notes = [WAITING]
  const sent = stub(() => ({ statements: [], notes }))
  show()
  const waiting = await screen.findByRole('region', { name: 'Noticed, not in your atlas yet' })
  expect(within(waiting).getByText('“I froze in the meeting”')).toBeInTheDocument()
  expect(within(waiting).getByText(/he read this back to you · You said this is right/)).toBeInTheDocument()
  notes = []
  fireEvent.click(within(waiting).getByRole('button', { name: /^Dismiss/ }))
  expect(await screen.findByText('Ljós has not noted anything yet.')).toBeInTheDocument()
  expect(sent.map((call) => call.key)).toContain('POST /noted/notes/k1/dismiss')
})

test('confirming stores the verdict and shows it', async () => {
  let doc: Noted = { statements: [DREAD], notes: [] }
  const sent = stub(() => doc)
  show()
  const button = await screen.findByRole('button', { name: 'That is right' })
  doc = { statements: [{ ...DREAD, verdict: 'confirmed', verdict_origin: 'noted', verdict_at: AT }], notes: [] }
  fireEvent.click(button)
  expect(await screen.findByText(/You said this is right, here/)).toBeInTheDocument()
  expect(sent.find((call) => call.key === 'POST /statements/s1/review')?.body).toEqual({
    verdict: 'confirmed',
    text: null,
  })
  expect(screen.getByRole('button', { name: 'That is right' })).toBeDisabled()
})

test('a verdict read in conversation says where it came from and can still be changed', async () => {
  stub(() => ({ statements: [{ ...DREAD, verdict: 'confirmed', verdict_origin: 'playback', verdict_at: AT }], notes: [] }))
  show()
  expect(await screen.findByText(/You said this is right, in conversation/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Correct' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Remove' })).toBeEnabled()
})

test('a correction sends the owner’s wording and waits for the worker', async () => {
  const sent = stub(() => ({ statements: [DREAD], notes: [] }), { status: 'queued' })
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Correct' }))
  const box = screen.getByLabelText('In your own words')
  expect(box).toHaveValue('They felt dread before the review.')
  expect(screen.getByText('Your exact words above stay as you said them.')).toBeInTheDocument()
  fireEvent.change(box, { target: { value: 'I was uneasy before the review.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save correction' }))
  await waitFor(() => expect(sent.map((call) => call.key)).toContain('GET /jobs/j1'))
  expect(sent.find((call) => call.key === 'POST /statements/s1/review')?.body).toEqual({
    verdict: 'wrong',
    text: 'I was uneasy before the review.',
  })
  await waitFor(() => expect(screen.queryByLabelText('In your own words')).toBeNull())
})

test('removing sends the verdict and the statement leaves the list', async () => {
  let doc: Noted = { statements: [DREAD], notes: [] }
  const sent = stub(() => doc, { status: 'succeeded' })
  show()
  const remove = await screen.findByRole('button', { name: 'Remove' })
  doc = { statements: [], notes: [] }
  fireEvent.click(remove)
  expect(await screen.findByText('Ljós has not noted anything yet.')).toBeInTheDocument()
  expect(sent.find((call) => call.key === 'POST /statements/s1/review')?.body).toEqual({
    verdict: 'removed',
    text: null,
  })
})
