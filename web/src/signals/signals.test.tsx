import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import type { SignalImport, SignalSeries } from '../api/client'
import { statusLine } from './Imports'
import { originLine, spanLine, valueLine } from './labels'
import { axisTicks } from './SignalChart'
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
        const made = path === '/signal-imports' ? { ...brought('imp-new', 'waiting'), upload: UPLOAD } : { id: 'new' }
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

test('with nothing yet, the page offers a first series and no entry form', async () => {
  const sent = stub()
  render(<SignalsPage />)
  const form = await screen.findByRole('form', { name: 'Add a series' })
  expect(screen.queryByRole('form', { name: 'Enter a value' })).toBeNull()
  fireEvent.change(within(form).getByLabelText('What it measures'), { target: { value: 'Coffee' } })
  fireEvent.change(within(form).getByLabelText('Unit (optional)'), { target: { value: 'cups' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Add this series' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'POST', path: '/signals', body: { name: 'Coffee', unit: 'cups' } })
})

test('a value is entered by hand for any series, one from a file included', async () => {
  const sent = stub({
    list: [series('custom_a1', 'Coffee', { unit: 'cups' }), series('steps', 'Steps', { origin: 'import', importer: 'apple_health', visible: false })],
  })
  render(<SignalsPage />)
  const form = await screen.findByRole('form', { name: 'Enter a value' })
  fireEvent.change(within(form).getByLabelText('Series'), { target: { value: 'steps' } })
  fireEvent.change(within(form).getByLabelText('When'), { target: { value: '2027-03-01T08:30' } })
  fireEvent.change(within(form).getByLabelText('Value'), { target: { value: '4,5' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Save this value' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  const saved = changes(sent)[0]
  expect(saved).toMatchObject({ method: 'POST', path: '/signals/steps/points' })
  expect(saved?.body).toEqual({ at: new Date('2027-03-01T08:30').toISOString(), value: 4.5 })
})

test('something that is not a number is not sent', async () => {
  const sent = stub({ list: [series('custom_a1', 'Coffee')] })
  render(<SignalsPage />)
  const form = await screen.findByRole('form', { name: 'Enter a value' })
  fireEvent.change(within(form).getByLabelText('Value'), { target: { value: 'a few' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Save this value' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Give a time and a number.')
  expect(changes(sent)).toHaveLength(0)
})

test('the latest values of the chosen series are listed, and one can be removed', async () => {
  const sent = stub({
    list: [series('custom_a1', 'Coffee', { unit: 'cups' })],
    values: { custom_a1: [point('p1', '2027-03-01T08:00:00Z', 2), point('p2', '2027-03-02T08:00:00Z', 3, true)] },
  })
  render(<SignalsPage />)
  const latest = await screen.findByRole('list', { name: 'Latest values of Coffee' })
  const rows = within(latest).getAllByRole('listitem')
  expect(rows).toHaveLength(2)
  // Newest first.
  expect(rows[0]).toHaveTextContent('3 cups')
  expect(rows[0]).toHaveTextContent('from a file')
  fireEvent.click(within(rows[1] as HTMLElement).getByRole('button', { name: /Remove/ }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'DELETE', path: '/signals/custom_a1/points/p1' })
})

test('removing a series asks first', async () => {
  const sent = stub({ list: [series('custom_a1', 'Coffee')] })
  const confirm = vi.fn(() => false)
  vi.stubGlobal('confirm', confirm)
  render(<SignalsPage />)
  const list = await screen.findByRole('list', { name: 'Your series' })
  fireEvent.click(within(list).getByRole('button', { name: /Remove\s*Coffee/ }))
  expect(confirm).toHaveBeenCalled()
  expect(changes(sent)).toHaveLength(0)
  confirm.mockReturnValue(true)
  fireEvent.click(within(list).getByRole('button', { name: /Remove\s*Coffee/ }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'DELETE', path: '/signals/custom_a1' })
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

test('only a series that is switched on is charted, and the switch is the owner’s', async () => {
  const sent = stub({
    list: [
      series('custom_a1', 'Coffee', { unit: 'cups', first_at: '2027-02-01T08:00:00Z', last_at: '2027-02-02T08:00:00Z' }),
      series('steps', 'Steps', { origin: 'import', importer: 'apple_health', visible: false }),
    ],
    values: { custom_a1: [point('p1', '2027-02-01T08:00:00Z', 2), point('p2', '2027-02-02T08:00:00Z', 3)] },
  })
  render(<SignalsPage />)
  expect(await screen.findByRole('heading', { name: /Coffee/, level: 3 })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: /Steps/, level: 3 })).toBeNull()
  // The whole of the series, whatever today is.
  fireEvent.click(screen.getByRole('button', { name: 'Everything' }))
  await waitFor(() => {
    const asked = sent.filter((request) => request.path === '/signals/custom_a1' && request.query.get('since'))
    expect(asked[asked.length - 1]?.query.get('since')).toBe('2027-01-31T08:00:00.000Z')
  })
  expect(await screen.findByRole('img', { name: /^Coffee from .*in cups/ })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('checkbox', { name: /Chart\s*Steps/ }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'PATCH', path: '/signals/steps', body: { visible: true } })
})

test('with every series switched off, the page says so and draws nothing', async () => {
  stub({ list: [series('steps', 'Steps', { visible: false })] })
  render(<SignalsPage />)
  expect(await screen.findByText(/No series is switched on/)).toBeInTheDocument()
  expect(screen.queryByRole('group', { name: 'Period' })).toBeNull()
})

test('a file goes to storage, and then the worker is told', async () => {
  const sent = stub()
  render(<SignalsPage />)
  const form = await screen.findByRole('form', { name: 'Bring a file in' })
  fireEvent.change(within(form).getByLabelText('Kind of file'), { target: { value: 'csv' } })
  const file = new File(['date,value\n2027-03-01,2\n'], 'coffee.csv', { type: 'text/csv' })
  fireEvent.change(within(form).getByLabelText(/^File/), { target: { files: [file] } })
  fireEvent.change(within(form).getByLabelText(/Series name/), { target: { value: ' Coffee ' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Send this file' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(3))
  const [made, put, told] = changes(sent)
  expect(made).toMatchObject({ method: 'POST', path: '/signal-imports', body: { importer: 'csv', content_type: 'text/csv' } })
  expect(put).toMatchObject({ method: 'PUT', path: '/put-here' })
  expect(told).toMatchObject({ method: 'POST', path: '/signal-imports/imp-new/complete', body: { series_name: 'Coffee' } })
})

test('what became of a file is said in plain words', async () => {
  expect(statusLine(brought('a', 'queued'))).toBe('Being read')
  expect(statusLine(brought('a', 'failed', { error: 'csv_needs_series' }))).toMatch(/no series column/)
  expect(statusLine(brought('a', 'failed', { error: 'unexpected_error' }))).toBe('The file could not be read.')
  expect(statusLine(brought('a', 'done', { points_read: 20, points_added: 0 }))).toMatch(/Nothing new/)
  const done = brought('b', 'done', { points_added: 20, range_from: '2027-02-01T12:00:00Z', range_to: '2027-02-10T12:00:00Z' })
  expect(statusLine(done)).toMatch(/^Values from .* to .*\. 20 new values\.$/)
  stub({ imports: [done, brought('c', 'waiting')] })
  render(<SignalsPage />)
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
  render(<SignalsPage />)
  expect(await screen.findByRole('img', { name: /^Coffee from/ })).toBeInTheDocument()
  await waitFor(() => expect(sent.some((request) => request.path === '/timeline')).toBe(true))
  // Medication is away for now (D-130): what was logged is kept and not drawn.
  expect(screen.queryByRole('list', { name: 'Marked on the chart' })).toBeNull()
  expect(document.body).not.toHaveTextContent('Inventol')
})
