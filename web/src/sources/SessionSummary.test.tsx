import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import SessionSummary from './SessionSummary'

afterEach(async () => {
  // Unmount first, and let a request already on its way finish against the stub:
  // nothing may reach the real network.
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
})

// Invented words only.
function cited(id: string, role: string, text: string) {
  return {
    kind: 'statement',
    id,
    text,
    speaker_role: role,
    source_id: 's1',
    segment_id: `g-${id}`,
    status_line: null,
    is_hypothesis: false,
  }
}

const SUMMARY = {
  id: 'i1',
  kind: 'session_summary',
  source_id: 's1',
  period_from: '2026-04-02T09:00:00Z',
  period_to: '2026-04-02T09:00:00Z',
  written_at: '2026-04-02T11:00:00Z',
  model: 'an-invented-model',
  held_back: 0,
  paragraphs: [
    {
      index: 0,
      text: 'You talked about sleeping badly.',
      section: null,
      label: null,
      cited: [cited('t1', 'self', 'I slept badly all week.'), cited('t3', 'self', 'It was a long week.')],
    },
    {
      // Its place among the stored paragraphs: the one before it is held back.
      index: 2,
      text: 'Your therapist observed that you seem worn down.',
      section: null,
      label: null,
      cited: [cited('t2', 'therapist', 'That sounds wearing.')],
    },
  ],
}

/** What was flagged for therapy in the test that is running. */
const flagged: object[] = []

/** Answer the summary route with each state in turn (the last one repeats), and keep what was sent. */
function stub(...states: object[]) {
  const sent: string[] = []
  flagged.length = 0
  let reads = 0
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      if (path === '/therapy/flags') {
        if (request.method === 'PUT') flagged.push((await request.json()) as object)
        const body = request.method === 'PUT' ? { id: 'f1', ...flagged[flagged.length - 1] } : { flags: [] }
        return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
      }
      sent.push(`${request.method} ${path}`)
      const state = request.method === 'POST' ? { summary: null, pending: true } : states[Math.min(reads++, states.length - 1)]
      return new Response(JSON.stringify(state), {
        status: request.method === 'POST' ? 202 : 200,
        headers: { 'content-type': 'application/json' },
      })
    }),
  )
  return sent
}

function show() {
  render(
    <MemoryRouter>
      <SessionSummary sourceId="s1" />
    </MemoryRouter>,
  )
}

test('a summary says an AI wrote it and shows what each paragraph rests on', async () => {
  stub({ summary: SUMMARY, pending: false })
  show()

  const section = await screen.findByRole('region', { name: 'Summary of the session' })
  expect(section).toHaveTextContent('Written by AI from the statements this session gave your atlas')
  expect(within(section).getByText('You talked about sleeping badly.')).toBeInTheDocument()
  expect(within(section).getByText('Rests on 2 statements')).toBeInTheDocument()
  expect(within(section).getByText('Rests on 1 statement')).toBeInTheDocument()

  // The therapist's words are shown as the therapist's.
  const theirs = within(section).getByText('That sounds wearing.').closest('li') as HTMLElement
  expect(within(theirs).getByText('Therapist')).toBeInTheDocument()
  expect(within(theirs).getByRole('link', { name: 'Open in transcript' })).toHaveAttribute(
    'href',
    '/sources/s1?quote=t2#segment-g-t2',
  )
  expect(within(section).getByRole('button', { name: 'Write it again' })).toBeInTheDocument()
  expect(screen.queryByTestId('summary-held-back')).toBeNull()
})

test('paragraphs held back are counted and never shown', async () => {
  stub({ summary: { ...SUMMARY, paragraphs: SUMMARY.paragraphs.slice(0, 1), held_back: 1 }, pending: false })
  show()

  expect(await screen.findByTestId('summary-held-back')).toHaveTextContent(
    '1 paragraph is not shown, because something it rested on has been deleted.',
  )
  expect(screen.queryByText(/worn down/)).toBeNull()
})

test('with no summary one can be asked for, and it appears when it is written', async () => {
  const sent = stub({ summary: null, pending: false }, { summary: null, pending: true }, { summary: SUMMARY, pending: false })
  show()

  expect(await screen.findByText('There is no summary of this session yet.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Write a summary' }))

  expect(await screen.findByRole('status')).toHaveTextContent('The summary is being written.')
  expect(sent).toContain('POST /sources/s1/summary')
  expect(screen.queryByRole('button', { name: /Write/ })).toBeNull()
  // It asks again until the worker has written it.
  await waitFor(() => expect(screen.getByText('You talked about sleeping badly.')).toBeInTheDocument(), {
    timeout: 6000,
  })
  expect(screen.queryByRole('status')).toBeNull()
}, 10_000)

test('a refusal to queue is said', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) =>
      request.method === 'POST'
        ? new Response(JSON.stringify({ error: { code: 'x', message: 'No.' } }), {
            status: 500,
            headers: { 'content-type': 'application/json' },
          })
        : new Response(JSON.stringify({ summary: null, pending: false }), {
            status: 200,
            headers: { 'content-type': 'application/json' },
          }),
    ),
  )
  show()

  fireEvent.click(await screen.findByRole('button', { name: 'Write a summary' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('The summary could not be asked for.')
})

test('a paragraph is flagged for therapy by its place in the stored summary', async () => {
  stub({ summary: SUMMARY, pending: false })
  show()

  const buttons = await screen.findAllByRole('button', { name: 'Bring to therapy: this paragraph' })
  expect(buttons).toHaveLength(2)
  await waitFor(() => expect(buttons[1]).toBeEnabled())
  fireEvent.click(buttons[1] as HTMLElement)

  await waitFor(() => expect(flagged).toEqual([{ target_kind: 'insight', target_id: 'i1', part: 2 }]))
  expect(await screen.findByRole('button', { name: 'Flagged for therapy: this paragraph' })).toBeInTheDocument()
})
