import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { Experiment, Watched } from '../api/client'
import ExperimentPage from './ExperimentPage'
import ExperimentsPage from './ExperimentsPage'
import { dateInput, fourWeeksFrom } from './labels'

afterEach(async () => {
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
})

function experiment(more: Partial<Experiment> = {}): Experiment {
  return {
    id: 'x1',
    title: 'No screens after nine',
    question: 'Do I sleep longer when the phone stays in the kitchen?',
    linked: [],
    series_key: 'check_in.sleep_hours',
    starts_on: '2026-03-02',
    ends_on: '2026-03-29',
    state: 'running',
    ended: false,
    outcome_source_id: null,
    closed_at: null,
    ...more,
  }
}

const WATCHED: Watched = {
  key: 'check_in.sleep_hours',
  name: 'Sleep, from check-ins',
  unit: 'hours',
  found: true,
  since: '2026-03-02T00:00:00Z',
  until: '2026-03-30T00:00:00Z',
  values: [
    { at: '2026-03-03T08:00:00Z', value: 6 },
    { at: '2026-03-20T08:00:00Z', value: 7.5 },
  ],
}
const STEP = { type: 'behaviour', kind: null, status: 'stated', status_line: 'You said this', is_hypothesis: false, labels: {} }
const PATTERN = {
  id: 'p1',
  name: 'an invented pattern',
  status: 'hypothesis',
  status_line: 'A guess from your sources',
  is_hypothesis: true,
  found_at: null,
  steps: [
    { ...STEP, id: 'n1', name: 'checking the phone' },
    { ...STEP, id: 'n2', name: 'dread', type: 'feeling', status: 'hypothesis', status_line: 'A guess', is_hypothesis: true },
    { ...STEP, id: 'n1', name: 'checking the phone' },
  ],
  event_count: 2,
  source_count: 2,
  events: [],
}

interface Sent {
  method: string
  path: string
  body: unknown
}

function stub(current: { experiment: Experiment }, watched: Watched | null = WATCHED) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      const json = { 'content-type': 'application/json' }
      const body = request.method === 'GET' || request.method === 'DELETE' ? null : await request.json().catch(() => null)
      sent.push({ method: request.method, path, body })
      if (request.method === 'DELETE') return new Response(null, { status: 204 })
      let answer: unknown = current.experiment
      if (path === '/patterns/p1') answer = PATTERN
      else if (path.endsWith('/watched')) answer = watched
      else if (path === '/experiments' && request.method === 'GET') {
        answer = {
          experiments: [current.experiment],
          watchable: [
            { key: 'check_in.mood', name: 'Mood', unit: '1 to 5' },
            { key: 'steps', name: 'Steps', unit: 'count' },
          ],
        }
      } else if (request.method === 'PATCH') {
        const change = body as { state?: 'closed'; outcome?: string }
        current.experiment = {
          ...current.experiment,
          state: change.state ?? current.experiment.state,
          ended: false,
          outcome_source_id: change.outcome ? 's9' : current.experiment.outcome_source_id,
        }
        answer = current.experiment
      }
      return new Response(JSON.stringify(answer), { status: request.method === 'POST' ? 201 : 200, headers: json })
    }),
  )
  return sent
}

function show(at = '/experiments/x1') {
  return render(
    <MemoryRouter initialEntries={[at]}>
      <Routes>
        <Route path="/experiments" element={<ExperimentsPage />} />
        <Route path="/experiments/:experimentId" element={<ExperimentPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

const changes = (sent: Sent[]) => sent.filter((request) => request.method !== 'GET')

test('four weeks from a first day is twenty-eight days with that day', () => {
  expect(fourWeeksFrom('2026-03-02')).toBe('2026-03-29')
  expect(fourWeeksFrom('2026-12-20')).toBe('2027-01-16')
  expect(dateInput(new Date(2026, 0, 5))).toBe('2026-01-05')
})

test('the list says what the page is for, and a new experiment is four weeks with something to watch', async () => {
  const sent = stub({ experiment: experiment() })
  show('/experiments')
  expect(await screen.findByRole('link', { name: 'No screens after nine' })).toHaveAttribute('href', '/experiments/x1')
  expect(screen.getByText(/Nothing here says whether it worked/)).toBeInTheDocument()
  expect(screen.getByText(/^Running/)).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('What you are trying'), { target: { value: 'A walk before breakfast' } })
  fireEvent.change(screen.getByLabelText('Something to watch'), { target: { value: 'steps' } })
  fireEvent.change(screen.getByLabelText('First day'), { target: { value: '2026-04-06' } })
  expect(screen.getByLabelText('Last day')).toHaveValue('2026-05-03')
  fireEvent.click(screen.getByRole('button', { name: 'Start the experiment' }))
  await waitFor(() =>
    expect(changes(sent)).toEqual([
      {
        method: 'POST',
        path: '/experiments',
        body: { title: 'A walk before breakfast', question: '', series_key: 'steps', starts_on: '2026-04-06', ends_on: '2026-05-03', linked_node_ids: [] },
      },
    ]),
  )
  expect(await screen.findByRole('heading', { level: 1, name: 'No screens after nine' })).toBeInTheDocument()
})

test('started from a pattern, an experiment concerns its steps, each once, and a guess is labelled', async () => {
  const sent = stub({ experiment: experiment() })
  show('/experiments?from=p1')
  const items = await screen.findByRole('list', { name: 'Items this experiment concerns' })
  expect(within(items).getAllByRole('listitem')).toHaveLength(2)
  expect(within(items).getByText(/A guess/)).toBeInTheDocument()
  fireEvent.click(within(items).getByRole('button', { name: 'Remove dread' }))
  fireEvent.change(screen.getByLabelText('What you are trying'), { target: { value: 'Phone in the kitchen' } })
  fireEvent.click(screen.getByRole('button', { name: 'Start the experiment' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect((changes(sent)[0]?.body as { linked_node_ids: string[] }).linked_node_ids).toEqual(['n1'])
})

test('a running experiment shows what it watches and does not ask how it went', async () => {
  stub({ experiment: experiment({ linked: [{ ...STEP, id: 'n2', name: 'dread', status: 'hypothesis', status_line: 'A guess', is_hypothesis: true } as Experiment['linked'][number]] }) })
  show()
  expect(await screen.findByRole('heading', { level: 2, name: /Sleep, from check-ins/ })).toBeInTheDocument()
  const table = screen.getByRole('table')
  expect(within(table).getAllByRole('row')).toHaveLength(3)
  expect(within(table).getByText('7.5 hours')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'dread' })).toHaveAttribute('href', '/atlas?node=n2')
  expect(screen.getByText('A guess')).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'How did it go?' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'End it early' }))
  expect(screen.getByRole('heading', { name: 'How did it go?' })).toBeInTheDocument()
})

test('once its last day has passed it asks how it went, and closes with a chart and a note', async () => {
  const current = { experiment: experiment({ ended: true }) }
  const sent = stub(current)
  show()
  expect(await screen.findByRole('heading', { name: 'How did it go?' })).toBeInTheDocument()
  expect(screen.getByText(/Its last day has passed/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Close with this note' })).toBeDisabled()
  fireEvent.change(screen.getByLabelText(/In your own words/), { target: { value: ' An invented line about sleeping longer. ' } })
  expect(screen.getByRole('button', { name: 'Close without a note' })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Close with this note' }))
  await waitFor(() =>
    expect(changes(sent)).toEqual([{ method: 'PATCH', path: '/experiments/x1', body: { state: 'closed', outcome: 'An invented line about sleeping longer.' } }]),
  )
  expect(await screen.findByRole('link', { name: 'Read your note' })).toHaveAttribute('href', '/sources/s9')
  expect(screen.getByText(/^Closed/)).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'How did it go?' })).not.toBeInTheDocument()
  // The chart stays.
  expect(screen.getByRole('table')).toBeInTheDocument()
})

test('closed without a note, it can still be given one', async () => {
  const current = { experiment: experiment({ ended: true }) }
  const sent = stub(current)
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Close without a note' }))
  await waitFor(() => expect(changes(sent)).toEqual([{ method: 'PATCH', path: '/experiments/x1', body: { state: 'closed' } }]))
  fireEvent.change(await screen.findByLabelText(/In your own words/), { target: { value: 'An invented line, later.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Keep this note' }))
  await waitFor(() => expect(changes(sent)[1]).toEqual({ method: 'PATCH', path: '/experiments/x1', body: { outcome: 'An invented line, later.' } }))
})

test('an experiment that watches nothing, or whose series is gone, says so', async () => {
  stub({ experiment: experiment({ series_key: null }) }, null)
  show()
  expect(await screen.findByText('This experiment watches nothing.')).toBeInTheDocument()
  cleanup()
  stub({ experiment: experiment({ series_key: 'steps' }) }, { ...WATCHED, key: 'steps', found: false, values: [] })
  show()
  expect(await screen.findByText('The series this experiment watched is no longer there.')).toBeInTheDocument()
})
