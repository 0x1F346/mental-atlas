import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import type { SignalSeries } from '../api/client'
import { originLine, spanLine, valueLine } from './labels'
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

interface Sent {
  method: string
  path: string
  query: URLSearchParams
  body: unknown
}

interface Stub {
  list?: SignalSeries[]
  values?: Record<string, unknown[]>
  imports?: unknown[]
}

/** Answer the page's lists, and keep every request. */
function stub({ list = [], values = {}, imports = [] }: Stub = {}) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const url = new URL(request.url)
      const path = url.pathname.replace('/api/v1', '')
      const json = { 'content-type': 'application/json' }
      const body = request.method === 'GET' || request.method === 'DELETE' ? null : await request.json()
      sent.push({ method: request.method, path, query: url.searchParams, body })
      if (request.method === 'DELETE') return new Response(null, { status: 204 })
      if (request.method !== 'GET') {
        return new Response(JSON.stringify({ id: 'new' }), { status: request.method === 'POST' ? 201 : 200, headers: json })
      }
      let answer: unknown
      if (path === '/signals') answer = { series: list }
      else if (path === '/signal-imports') answer = { imports }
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
