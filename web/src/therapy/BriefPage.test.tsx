import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { InsightParagraph } from '../api/client'
import { briefAsText, sectionsOf } from './brief'
import BriefPage from './BriefPage'
import { formatWhen } from './labels'

afterEach(async () => {
  // Unmount first, and let a request already on its way finish against the stub:
  // nothing may reach the real network.
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

// Invented words only.
const AT = '2027-02-11T13:00:00Z'
const APPOINTMENT = { id: 'a1', at: AT, notes_for_session: 'Ask about the review.', source_id: null, source_title: null }

type Cited = InsightParagraph['cited'][number]

function cited(kind: Cited['kind'], id: string, text: string, more: Partial<Cited> = {}): Cited {
  return { kind, id, text, speaker_role: null, source_id: null, segment_id: null, status_line: null, is_hypothesis: false, due_on: null, ...more }
}
const SAID: Partial<Cited> = { speaker_role: 'self', source_id: 's1', segment_id: 'g1' }
const PARAGRAPHS: InsightParagraph[] = [
  {
    index: 0,
    text: '“dread” came up twice.',
    section: 'since',
    label: null,
    cited: [cited('node', 'n1', 'dread'), cited('statement', 't1', 'Dread again on Sunday night.', SAID)],
  },
  {
    index: 1,
    text: 'A possible tension, a guess: wanting rest and fearing it.',
    section: 'found',
    label: 'hypothesis',
    cited: [cited('derived', 'd1', 'wanting rest and fearing it', { is_hypothesis: true })],
  },
  { index: 2, text: 'Write down one thing each evening', section: 'homework', label: null, cited: [cited('homework', 'h1', 'Write down one thing each evening')] },
]
const BUILT = {
  id: 'i1',
  kind: 'session_brief',
  source_id: null,
  period_from: '2027-01-28T13:00:00Z',
  period_to: '2027-02-09T10:00:00Z',
  written_at: '2027-02-09T10:00:00Z',
  model: null,
  held_back: 0,
  paragraphs: PARAGRAPHS,
}

function brief(more: object = {}) {
  return { appointment: APPOINTMENT, built: BUILT, built_at: '2027-02-09T10:00:00Z', pending: false, text: null, edited_at: null, ...more }
}

interface Sent {
  method: string
  body: unknown
}

/** Answer reads with each state in turn (the last repeats); a write answers with `afterWrite` of what was sent. */
function stub(states: object[], afterWrite: (sent: Sent) => object = () => states[states.length - 1] ?? {}) {
  const sent: Sent[] = []
  let reads = 0
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const json = { 'content-type': 'application/json' }
      if (request.method === 'GET') {
        return new Response(JSON.stringify(states[Math.min(reads++, states.length - 1)]), { status: 200, headers: json })
      }
      const made = { method: request.method, body: await request.json() }
      sent.push(made)
      return new Response(JSON.stringify(afterWrite(made)), { status: request.method === 'POST' ? 202 : 200, headers: json })
    }),
  )
  return sent
}

function show() {
  render(
    <MemoryRouter initialEntries={['/therapy/brief/a1']}>
      <Routes>
        <Route path="/therapy/brief/:appointmentId" element={<BriefPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

test('sections come in a fixed order, and the text version keeps the quotes', () => {
  const mixed = [PARAGRAPHS[2], PARAGRAPHS[0], PARAGRAPHS[1]].filter((p) => p !== undefined)
  expect(sectionsOf(mixed).map(([section]) => section)).toEqual(['since', 'found', 'homework'])
  expect(briefAsText('Thursday', PARAGRAPHS, 'Ask about the review.')).toBe(
    [
      'Brief for my session on Thursday',
      '',
      'What came up since the last session',
      '- “dread” came up twice.',
      '    "Dread again on Sunday night."',
      '',
      'What the atlas found, as guesses',
      '- A possible tension, a guess: wanting rest and fearing it.',
      '',
      'Homework still open',
      '- Write down one thing each evening',
      '',
      'My notes',
      'Ask about the review.',
      '',
    ].join('\n'),
  )
})

test('the built brief is shown by section, with quotes and with guesses labelled', async () => {
  const sent = stub([brief()])
  show()

  expect(await screen.findByRole('heading', { name: formatWhen(AT) })).toBeInTheDocument()
  const built = screen.getByRole('region', { name: 'The brief' })
  expect(within(built).getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual([
    'What came up since the last session',
    'What the atlas found, as guesses',
    'Homework still open',
    'My notes for this session',
  ])
  expect(within(built).getByText('Dread again on Sunday night.')).toBeInTheDocument()
  const guess = within(built).getByText(/A possible tension/).closest('li') as HTMLElement
  expect(within(guess).getByText('Hypothesis')).toBeInTheDocument()
  expect(within(built).getByText('Ask about the review.')).toBeInTheDocument()
  expect(screen.getByText(/Building uses no AI model/)).toBeInTheDocument()
  // It was already built: nothing is asked for on opening.
  expect(sent).toEqual([])
})

test('a brief never built is asked for once on opening, and shown when it is ready', async () => {
  const sent = stub([brief({ built: null, built_at: null }), brief()], () => brief({ built: null, built_at: null, pending: true }))
  show()

  expect(await screen.findByRole('status')).toHaveTextContent('The brief is being put together.')
  expect(sent).toEqual([{ method: 'POST', body: { appointment_id: 'a1' } }])
  await waitFor(() => expect(screen.getByText('“dread” came up twice.')).toBeInTheDocument(), { timeout: 5000 })
  expect(sent).toHaveLength(1)
}, 10_000)

test('editing starts from the built brief and saves the owner’s own version', async () => {
  const sent = stub([brief()], (made) => brief({ text: (made.body as { text: string }).text, edited_at: '2027-02-09T11:00:00Z' }))
  show()

  fireEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  const editor = screen.getByRole('textbox', { name: 'Your brief' }) as HTMLTextAreaElement
  expect(editor.value).toBe(briefAsText(formatWhen(AT), PARAGRAPHS, 'Ask about the review.'))
  fireEvent.change(editor, { target: { value: 'My own invented brief.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))

  await waitFor(() => expect(sent).toEqual([{ method: 'PUT', body: { appointment_id: 'a1', text: 'My own invented brief.' } }]))
})

test('the owner’s version is what is shown, and can be put aside', async () => {
  const sent = stub([brief({ text: 'My own invented brief.', edited_at: '2027-02-09T11:00:00Z' })], () => brief())
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  show()

  const own = await screen.findByRole('region', { name: 'Your brief' })
  expect(own).toHaveTextContent('My own invented brief.')
  expect(screen.queryByRole('region', { name: 'The brief' })).toBeNull()
  // What the atlas gives stays within reach, folded away.
  expect(screen.getByText('What the atlas gives now')).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: 'Start again from the atlas' }))
  await waitFor(() => expect(sent).toEqual([{ method: 'PUT', body: { appointment_id: 'a1', text: null } }]))
})

test('printing is one button, and lines held back are counted', async () => {
  stub([brief({ built: { ...BUILT, held_back: 2 } })])
  const print = vi.spyOn(window, 'print').mockImplementation(() => undefined)
  show()

  fireEvent.click(await screen.findByRole('button', { name: 'Print or save as PDF' }))

  expect(print).toHaveBeenCalledTimes(1)
  expect(screen.getByTestId('brief-held-back')).toHaveTextContent('2 lines are not shown')
})

test('an appointment that is not there says so', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify({ error: { code: 'appointment_not_found', message: 'No such appointment.' } }), { status: 404, headers: { 'content-type': 'application/json' } })),
  )
  show()

  expect(await screen.findByText('No such appointment.')).toBeInTheDocument()
})
