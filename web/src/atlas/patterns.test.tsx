import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { BlindSpot, Pattern, PatternDetail, Tension } from '../api/client'
import type { EvidenceItem } from '../map/types'
import { BlindSpotCard, TensionCard } from './DerivedCards'
import PatternsPage from './PatternsPage'

const GUESS = {
  status: 'hypothesis',
  status_line: 'Hypothesis: nobody has said this directly.',
  is_hypothesis: true,
  found_at: '2026-03-02T18:00:00Z',
} as const
const SEEN = {
  status: 'observed',
  status_line: 'Observed: your therapist has said this; you have not.',
  is_hypothesis: false,
  found_at: '2026-03-02T18:00:00Z',
} as const

function concept(id: string, type: 'feeling' | 'behaviour' | 'event' | 'belief' = 'feeling') {
  return { id, type, kind: null, name: id, status: 'stated', status_line: 'Stated: you have said this yourself.', is_hypothesis: false, labels: {} } as const
}

function quote(id: string, source: string, text: string): EvidenceItem {
  return {
    id,
    stance: 'supports',
    basis: 'explicit',
    statement_id: `st-${id}`,
    quote: text,
    text,
    kind: 'report',
    speaker_role: 'self',
    said_at: '2026-01-08T10:00:00Z',
    start_ms: null,
    end_ms: null,
    segment_id: `seg-${id}`,
    source_id: source,
    source_kind: 'journal',
    source_title: `Invented sitting ${source}`,
    source_occurred_at: '2026-01-08T10:00:00Z',
    audio_media_id: null,
    chapters: [],
  }
}

const PATTERN: Pattern = {
  id: 'p1',
  name: 'dread, then going quiet, then relief',
  ...GUESS,
  steps: [concept('dread'), concept('going quiet', 'behaviour'), concept('relief')],
  event_count: 2,
  source_count: 2,
}
const DETAIL: PatternDetail = {
  ...PATTERN,
  events: [
    { event: concept('The January review', 'event'), quotes: [quote('q1', 'one', 'An invented line about January.')] },
    { event: concept('The February review', 'event'), quotes: [quote('q2', 'two', 'An invented line about February.')] },
  ],
}
const TENSION: Tension = { id: 't1', name: 'rest and the promotion', ...GUESS, sides: [concept('rest'), concept('the promotion')], edge_id: 'e1' }
const BOTH_WAYS: Tension = { id: 't2', name: 'anger, both ways', ...GUESS, sides: [concept('anger')], edge_id: null }
const SPOT: BlindSpot = { id: 'b1', name: 'I will be found out', ...SEEN, concept: { ...concept('I will be found out', 'belief'), status: 'observed' }, source_count: 2 }

function stub(lists: { patterns?: Pattern[]; tensions?: Tension[]; spots?: BlindSpot[] } = {}) {
  const asked: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      asked.push(path)
      const answer =
        path === '/patterns'
          ? (lists.patterns ?? [PATTERN])
          : path === '/patterns/p1'
            ? DETAIL
            : path === '/tensions'
              ? (lists.tensions ?? [TENSION, BOTH_WAYS])
              : (lists.spots ?? [SPOT])
      return new Response(JSON.stringify(answer), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  return asked
}

afterEach(() => vi.unstubAllGlobals())

function show() {
  return render(
    <MemoryRouter>
      <PatternsPage />
    </MemoryRouter>,
  )
}

test('a pattern card shows its steps in order with its label, and opens to its quotes', async () => {
  const asked = stub()
  show()
  const card = await screen.findByRole('article', { name: 'Pattern: dread, then going quiet, then relief' })
  const steps = within(within(card).getByRole('list', { name: 'Steps, in order' })).getAllByRole('link')
  expect(steps.map((step) => step.textContent)).toEqual(['Feeling: dread', 'Behaviour: going quiet', 'Feeling: relief'])
  expect(steps[0]).toHaveAttribute('href', '/atlas?node=dread')
  expect(within(card).getByTestId('status-line')).toHaveTextContent('Hypothesis: nobody has said this directly.')
  expect(within(card).getByText('Seen in 2 events, from 2 sources.')).toBeInTheDocument()
  expect(within(card).getByRole('link', { name: 'Try an experiment about this' })).toHaveAttribute('href', '/experiments?from=p1')
  // The quotes are fetched only when asked for.
  expect(asked).not.toContain('/patterns/p1')
  fireEvent.click(within(card).getByRole('button', { name: 'Show the events and quotes' }))
  const january = await within(card).findByRole('list', { name: 'Quotes behind The January review' })
  expect(within(january).getByText('“An invented line about January.”')).toBeInTheDocument()
  expect(within(january).getByRole('link', { name: /Open in transcript/ })).toHaveAttribute('href', '/sources/one?quote=st-q1#segment-seg-q1')
  expect(within(card).getByText('Invented sitting two')).toBeInTheDocument()
  fireEvent.click(within(card).getByRole('button', { name: 'Hide the events and quotes' }))
  expect(within(card).queryByText('“An invented line about January.”')).toBeNull()
})

test('tensions and blind spots carry their labels and open to quotes', async () => {
  stub()
  show()
  const tension = await screen.findByRole('article', { name: 'Tension: rest and the promotion' })
  expect(within(tension).getByTestId('status-line')).toHaveTextContent('Hypothesis:')
  // Between two concepts, the quotes are those of the relationship that joins them.
  expect(within(tension).getByRole('link', { name: /See the quotes/ })).toHaveAttribute('href', '/atlas?node=rest&edge=e1')
  const bothWays = screen.getByRole('article', { name: 'Tension: anger, both ways' })
  expect(within(bothWays).getByText('This has been said both ways.')).toBeInTheDocument()
  expect(within(bothWays).getByRole('link', { name: /See the quotes/ })).toHaveAttribute('href', '/atlas?node=anger')
  const spot = screen.getByRole('article', { name: 'Blind spot: I will be found out' })
  // A blind spot is always labelled as an observation or a hypothesis.
  expect(within(spot).getByTestId('status-line')).toHaveTextContent('Observed: your therapist has said this; you have not.')
  expect(within(spot).getByText('It has come up in 2 sources.')).toBeInTheDocument()
})

test('with nothing found, each part says so', async () => {
  stub({ patterns: [], tensions: [], spots: [] })
  show()
  expect(await screen.findAllByText('None found yet.')).toHaveLength(3)
})

test('on the map a card opens quotes in place instead of leaving the page', () => {
  const onOpen = vi.fn()
  render(
    <MemoryRouter>
      <TensionCard tension={TENSION} onOpen={onOpen} />
      <BlindSpotCard spot={SPOT} onOpen={onOpen} />
    </MemoryRouter>,
  )
  const [tension, spot] = screen.getAllByRole('button', { name: /See the quotes/ })
  fireEvent.click(tension as HTMLElement)
  expect(onOpen).toHaveBeenLastCalledWith('rest', 'e1')
  fireEvent.click(spot as HTMLElement)
  expect(onOpen).toHaveBeenLastCalledWith('I will be found out', undefined)
})
