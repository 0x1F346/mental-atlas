import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { SignalImport, SignalSeries } from '../api/client'
import { kindOf } from './BringFile'
import { statusLine } from './Imports'
import { originLine, spanLine, valueLine } from './labels'
import { axisTicks } from './SignalChart'
import { sparkPath } from './SignalCard'
import SignalsPage from './SignalsPage'

afterEach(async () => {
  // Unmount first, and let a request already on its way finish against the stub:
  // nothing may reach the real network.
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
})

function series(key: string, name: string, more: Partial<SignalSeries> = {}): SignalSeries {
  return {
    key,
    name,
    unit: '',
    origin: 'manual',
    importer: null,
    visible: true,
    points: 0,
    first_at: null,
    last_at: null,
    ...more,
  }
}

function point(id: string, at: string, value: number, imported = false) {
  return { id, at, value, imported }
}

const UPLOAD = { url: 'https://storage.invalid/put-here', method: 'PUT', headers: { 'Content-Type': 'text/csv' }, expires_in: 600 }

function brought(id: string, status: SignalImport['status'], more: Partial<SignalImport> = {}): SignalImport {
  return {
    id,
    importer: 'csv',
    status,
    error: null,
    range_from: null,
    range_to: null,
    points_read: 0,
    points_added: 0,
    created_at: '2027-03-01T09:00:00Z',
    finished_at: null,
    ...more,
  }
}

interface Sent {
  method: string
  path: string
  query: URLSearchParams
  body: unknown
}

interface Stub {
  regimens?: unknown[]
  list?: SignalSeries[]
  values?: Record<string, unknown[]>
  imports?: unknown[]
}

/** Answer the page's lists, and keep every request. */
function stub({ list = [], values = {}, imports = [], regimens = [] }: Stub = {}) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request | string, init?: RequestInit) => {
      // The file itself is sent with a plain address, not through the API client.
      const request = typeof input === 'string' ? { url: input, method: init?.method ?? 'GET', json: async () => null } : input
      const url = new URL(request.url)
      const path = url.pathname.replace('/api/v1', '')
      const json = { 'content-type': 'application/json' }
      const bare = request.method === 'GET' || request.method === 'DELETE' || request.method === 'PUT'
      const body = bare ? null : await request.json()
      sent.push({ method: request.method, path, query: url.searchParams, body })
      if (request.method === 'DELETE') return new Response(null, { status: 204 })
      if (request.method === 'PUT') return new Response(null, { status: 200 })
      if (request.method !== 'GET') {
        const made = path === '/signal-imports' ? { ...brought('imp-new', 'waiting'), upload: UPLOAD } : { id: 'new', key: 'custom_new' }
        return new Response(JSON.stringify(made), { status: request.method === 'POST' ? 201 : 200, headers: json })
      }
      let answer: unknown
      if (path === '/signals') answer = { series: list }
      else if (path === '/signal-imports') answer = { imports }
      else if (path === '/timeline') answer = { since: '', until: '', entries: regimens }
      else {
        const key = path.replace('/signals/', '')
        answer = { ...list.find((row) => row.key === key), values: values[key] ?? [] }
      }
      return new Response(JSON.stringify(answer), { status: 200, headers: json })
    }),
  )
  return sent
}

function show(at = '/signals') {
  render(
    <MemoryRouter initialEntries={[at]}>
      <Routes>
        <Route path="/signals/:key?" element={<SignalsPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

async function addValue() {
  const open = await screen.findByRole('button', { name: 'Add a value' })
  await waitFor(() => expect(open).toBeEnabled())
  fireEvent.click(open)
  return screen.getByRole('form', { name: 'Add a value' })
}

const changes = (sent: Sent[]) => sent.filter((request) => request.method !== 'GET')

test('a series is described by where its values are, never by how many', () => {
  expect(valueLine(61, 'bpm')).toBe('61 bpm')
  expect(valueLine(7.256, '')).toBe('7.26')
  expect(spanLine(series('steps', 'Steps'))).toBe('No values yet')
  const line = spanLine(series('steps', 'Steps', { points: 40, first_at: '2027-02-01T12:00:00Z', last_at: '2027-02-14T12:00:00Z' }))
  expect(line).toMatch(/^Values from .* to /)
  expect(line).not.toMatch(/40/)
  expect(originLine(series('steps', 'Steps', { origin: 'import', importer: 'apple_health' }))).toBe('From a health export')
  expect(originLine(series('custom_1', 'Coffee'))).toBe('Entered by hand')
})

test('with nothing yet, a first value makes its measure with it', async () => {
  const sent = stub()
  show()
  const form = await addValue()
  expect(within(form).queryByLabelText('Measure')).toBeNull()
  fireEvent.change(within(form).getByLabelText('What you measure'), { target: { value: 'Coffee' } })
  fireEvent.change(within(form).getByLabelText('Unit (optional)'), { target: { value: 'cups' } })
  fireEvent.change(within(form).getByLabelText('Value'), { target: { value: '2' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(2))
  expect(changes(sent)[0]).toMatchObject({ method: 'POST', path: '/signals', body: { name: 'Coffee', unit: 'cups' } })
  expect(changes(sent)[1]).toMatchObject({ method: 'POST', path: '/signals/custom_new/points', body: { value: 2 } })
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('a value is entered by hand for any measure, one from a file included', async () => {
  const sent = stub({
    list: [series('custom_a1', 'Coffee', { unit: 'cups' }), series('steps', 'Steps', { origin: 'import', importer: 'apple_health', visible: false })],
  })
  show()
  const form = await addValue()
  fireEvent.change(within(form).getByLabelText('Measure'), { target: { value: 'steps' } })
  fireEvent.change(within(form).getByLabelText('When'), { target: { value: '2027-03-01T08:30' } })
  fireEvent.change(within(form).getByLabelText('Value'), { target: { value: '4,5' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'POST', path: '/signals/steps/points' })
  expect(changes(sent)[0]?.body).toEqual({ at: new Date('2027-03-01T08:30').toISOString(), value: 4.5 })
})

test('something that is not a number is not sent', async () => {
  const sent = stub({ list: [series('custom_a1', 'Coffee')] })
  show()
  const form = await addValue()
  fireEvent.change(within(form).getByLabelText('Value'), { target: { value: 'a few' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Give a time and a number.')
  expect(changes(sent)).toHaveLength(0)
})

test('a measure has its values listed, newest first, and one can be removed', async () => {
  const sent = stub({
    list: [series('custom_a1', 'Coffee', { unit: 'cups' })],
    values: { custom_a1: [point('p1', '2027-03-01T08:00:00Z', 2), point('p2', '2027-03-02T08:00:00Z', 3, true)] },
  })
  show('/signals/custom_a1')
  const latest = await screen.findByRole('list', { name: 'Latest values of Coffee' })
  const rows = within(latest).getAllByRole('listitem')
  expect(rows).toHaveLength(2)
  expect(rows[0]).toHaveTextContent('3 cups')
  expect(rows[0]).toHaveTextContent('from a file')
  fireEvent.click(within(rows[1] as HTMLElement).getByRole('button', { name: /Remove/ }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'DELETE', path: '/signals/custom_a1/points/p1' })
})

test('deleting a measure asks first', async () => {
  const sent = stub({ list: [series('custom_a1', 'Coffee')] })
  show('/signals/custom_a1')
  fireEvent.click(await screen.findByText('Name, unit and more'))
  fireEvent.click(screen.getByRole('button', { name: 'Delete this measure' }))
  fireEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Keep it' }))
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(changes(sent)).toHaveLength(0)
  fireEvent.click(screen.getByRole('button', { name: 'Delete this measure' }))
  fireEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Delete' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'DELETE', path: '/signals/custom_a1' })
  expect(await screen.findByRole('heading', { name: 'Body signals' })).toBeInTheDocument()
})

test('the value axis holds every value', () => {
  expect(axisTicks([])).toEqual([0, 1])
  const flat = axisTicks([61])
  expect(flat[0]).toBeLessThan(61)
  expect(flat[flat.length - 1]).toBeGreaterThan(61)
  const ticks = axisTicks([4200, 9100, 7350])
  expect(ticks[0]).toBeLessThanOrEqual(4200)
  expect(ticks[ticks.length - 1]).toBeGreaterThanOrEqual(9100)
  expect([...ticks].sort((a, b) => a - b)).toEqual(ticks)
})

test('the small line runs across its box, and a flat one through its middle', () => {
  expect(sparkPath([point('a', '2027-02-01T08:00:00Z', 2), point('b', '2027-02-02T08:00:00Z', 4)])).toBe('M0.0 40.0 L200.0 0.0')
  expect(sparkPath([point('a', '2027-02-01T08:00:00Z', 2), point('b', '2027-02-02T08:00:00Z', 2)])).toBe('M0.0 20.0 L200.0 20.0')
})

test('each measure that is shown has a card, and the others wait beneath', async () => {
  const sent = stub({
    list: [series('custom_a1', 'Coffee', { unit: 'cups' }), series('steps', 'Steps', { origin: 'import', importer: 'apple_health', visible: false })],
    values: { custom_a1: [point('p1', '2027-02-01T08:00:00Z', 2), point('p2', '2027-02-02T08:00:00Z', 3)] },
  })
  show()
  const cards = await screen.findByRole('list', { name: 'Your measures' })
  expect(within(cards).getAllByRole('listitem')).toHaveLength(1)
  await waitFor(() => expect(cards).toHaveTextContent('3 cups'))
  expect(within(cards).getByRole('link', { name: /Coffee/ })).toHaveAttribute('href', '/signals/custom_a1')
  fireEvent.click(screen.getByRole('button', { name: /Show\s*Steps/ }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'PATCH', path: '/signals/steps', body: { visible: true } })
})

test('a measure’s own page charts all of it when asked, and can hide it', async () => {
  const sent = stub({
    list: [series('custom_a1', 'Coffee', { unit: 'cups', first_at: '2027-02-01T08:00:00Z', last_at: '2027-02-02T08:00:00Z' })],
    values: { custom_a1: [point('p1', '2027-02-01T08:00:00Z', 2), point('p2', '2027-02-02T08:00:00Z', 3)] },
  })
  show('/signals/custom_a1')
  expect(await screen.findByRole('heading', { name: 'Coffee', level: 1 })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'All' }))
  await waitFor(() => {
    const asked = sent.filter((request) => request.path === '/signals/custom_a1' && request.query.get('since'))
    expect(asked[asked.length - 1]?.query.get('since')).toBe('2027-01-31T08:00:00.000Z')
  })
  expect(await screen.findByRole('img', { name: /^Coffee from .*in cups/ })).toBeInTheDocument()
  fireEvent.click(screen.getByText('Name, unit and more'))
  fireEvent.click(screen.getByRole('button', { name: 'Hide from your cards' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'PATCH', path: '/signals/custom_a1', body: { visible: false } })
})

test('an address for a measure that is not there says so', async () => {
  stub()
  show('/signals/gone')
  expect(await screen.findByText(/That measure is not here/)).toBeInTheDocument()
})

test('what a file is comes from its name, and it goes to storage before the worker is told', async () => {
  expect(kindOf(new File([''], 'export.zip'))).toBe('apple_health')
  expect(kindOf(new File([''], 'Export.XML'))).toBe('apple_health')
  expect(kindOf(new File([''], 'notes.pdf'))).toBeNull()
  const sent = stub()
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Bring in a file' }))
  const form = screen.getByRole('form', { name: 'Bring in a file' })
  fireEvent.change(within(form).getByLabelText('File'), { target: { files: [new File(['x'], 'notes.pdf')] } })
  expect(await screen.findByRole('alert')).toHaveTextContent('cannot be read here')
  expect(within(form).getByRole('button', { name: 'Bring it in' })).toBeDisabled()
  const file = new File(['date,value\n2027-03-01,2\n'], 'coffee.csv', { type: 'text/csv' })
  fireEvent.change(within(form).getByLabelText('File'), { target: { files: [file] } })
  // Named after the file until the owner says otherwise.
  expect(within(form).getByLabelText(/What it measures/)).toHaveValue('coffee')
  fireEvent.change(within(form).getByLabelText(/What it measures/), { target: { value: ' Coffee ' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Bring it in' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(3))
  const [made, put, told] = changes(sent)
  expect(made).toMatchObject({ method: 'POST', path: '/signal-imports', body: { importer: 'csv', content_type: 'text/csv' } })
  expect(put).toMatchObject({ method: 'PUT', path: '/put-here' })
  expect(told).toMatchObject({ method: 'POST', path: '/signal-imports/imp-new/complete', body: { series_name: 'Coffee' } })
})

test('what became of a file is said in plain words', async () => {
  expect(statusLine(brought('a', 'queued'))).toBe('Being read')
  expect(statusLine(brought('a', 'failed', { error: 'csv_needs_series' }))).toMatch(/does not say what it measures/)
  expect(statusLine(brought('a', 'failed', { error: 'unexpected_error' }))).toBe('The file could not be read.')
  expect(statusLine(brought('a', 'done', { points_read: 20, points_added: 0 }))).toMatch(/Nothing new/)
  const done = brought('b', 'done', { points_added: 20, range_from: '2027-02-01T12:00:00Z', range_to: '2027-02-10T12:00:00Z' })
  expect(statusLine(done)).toMatch(/^Values from .* to .*\. 20 new values\.$/)
  stub({ imports: [done, brought('c', 'waiting')] })
  show()
  const list = await screen.findByRole('list', { name: 'Files brought in' })
  // An import whose file never arrived is not listed.
  expect(within(list).getAllByRole('listitem')).toHaveLength(1)
  expect(list).toHaveTextContent('CSV file')
})

test('a change to what the owner takes is not marked on a signal chart while medication is away', async () => {
  const at = new Date(Date.now() - 20 * 86_400_000)
  const noon = new Date(Date.UTC(at.getFullYear(), at.getMonth(), at.getDate(), 12)).toISOString()
  const sent = stub({
    list: [series('custom_a1', 'Coffee', { first_at: noon, last_at: noon, points: 1 })],
    values: { custom_a1: [point('p1', noon, 2)] },
    regimens: [
      {
        kind: 'regimen_started',
        at: noon,
        date_only: true,
        ends_at: null,
        title: 'Inventol',
        detail: 'one tablet',
        ref_id: 'r1',
        sub_kind: null,
        planned: false,
        is_hypothesis: false,
      },
    ],
  })
  show('/signals/custom_a1')
  expect(await screen.findByRole('img', { name: /^Coffee from/ })).toBeInTheDocument()
  await waitFor(() => expect(sent.some((request) => request.path === '/timeline')).toBe(true))
  // Medication is away for now (D-130): what was logged is kept and not drawn.
  expect(screen.queryByRole('list', { name: 'Marked on the chart' })).toBeNull()
  expect(document.body).not.toHaveTextContent('Inventol')
})
