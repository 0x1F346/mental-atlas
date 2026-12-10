import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { CalendarFeed, SignalSeries, TimelineEntry } from '../api/client'
import { feedLine } from './CalendarFeeds'
import { kindLabel, laneOf, linkOf, regimenLine, whenLine } from './labels'
import TimelinePage from './TimelinePage'

afterEach(async () => {
  // Unmount first, and let a request already on its way finish against the stub:
  // nothing may reach the real network.
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
})

const DAY = 86_400_000
const ago = (days: number) => new Date(Date.now() - days * DAY).toISOString()

function entry(kind: TimelineEntry['kind'], title: string, more: Partial<TimelineEntry> = {}): TimelineEntry {
  return {
    kind,
    at: ago(10),
    date_only: kind !== 'source' && kind !== 'appointment',
    ends_at: null,
    title,
    detail: '',
    ref_id: `${kind}-1`,
    sub_kind: null,
    planned: false,
    is_hypothesis: false,
    ...more,
  }
}

function series(key: string, name: string, more: Partial<SignalSeries> = {}): SignalSeries {
  return { key, name, unit: '', origin: 'manual', importer: null, visible: true, points: 3, first_at: ago(60), last_at: ago(1), ...more }
}

function feed(more: Partial<CalendarFeed> = {}): CalendarFeed {
  return { id: 'f1', name: 'Mine', host: 'calendar.invalid', status: 'ok', error: null, last_fetched_at: ago(0), ...more }
}

interface Stub {
  feeds?: CalendarFeed[]
  entries?: TimelineEntry[]
  checkIns?: unknown[]
  list?: SignalSeries[]
}

function stub({ entries = [], checkIns = [], list = [], feeds = [] }: Stub = {}) {
  const asked: { method: string; path: string; query: URLSearchParams; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const url = new URL(request.url)
      const path = url.pathname.replace('/api/v1', '')
      const body = request.method === 'POST' && request.headers.get('content-type') ? await request.json() : null
      asked.push({ method: request.method, path, query: url.searchParams, body })
      if (request.method === 'DELETE') return new Response(null, { status: 204 })
      let answer: unknown
      if (path.startsWith('/calendar-feeds')) {
        answer = request.method === 'GET' ? { feeds } : feed({ status: 'waiting' })
        return new Response(JSON.stringify(answer), { status: 200, headers: { 'content-type': 'application/json' } })
      }
      if (path === '/timeline') answer = { since: url.searchParams.get('since'), until: url.searchParams.get('until'), entries }
      else if (path === '/check-ins') answer = { check_ins: checkIns }
      else if (path === '/signals') answer = { series: list }
      else {
        const found = list.find((row) => `/signals/${row.key}` === path)
        answer = { ...found, values: [{ id: 'p1', at: ago(5), value: 7, imported: false }] }
      }
      return new Response(JSON.stringify(answer), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  return asked
}

function show() {
  return render(
    <MemoryRouter>
      <TimelinePage />
    </MemoryRouter>,
  )
}

test('an entry is worded by what it is, and leads to where it lives', () => {
  const source = entry('source', 'A session', { sub_kind: 'therapy_session', ref_id: 's1' })
  expect(kindLabel(source)).toBe('Therapy session')
  expect(linkOf(source)).toBe('/sources/s1')
  expect(laneOf(source)).toBe('sources')
  const planned = entry('event', 'The wedding', { planned: true, sub_kind: 'month', at: '2027-03-20T12:00:00Z', ref_id: 'n1' })
  expect(kindLabel(planned)).toBe('Planned event')
  expect(linkOf(planned)).toBe('/atlas?node=n1')
  // A date known to the month is said as a month, with no day.
  expect(whenLine(planned)).toMatch(/2027/)
  expect(whenLine(planned)).not.toMatch(/20\b/)
  expect(whenLine(entry('event', 'Long ago', { sub_kind: 'year', at: '2019-06-01T12:00:00Z' }))).toBe('2019')
  const changed = entry('regimen_changed', 'Inventol', { detail: 'one tablet → two tablets' })
  expect(laneOf(changed)).toBe('medication')
  expect(regimenLine(changed)).toBe('Dose changed: Inventol, one tablet → two tablets')
  expect(linkOf(entry('appointment', 'Therapy appointment'))).toBe('/therapy')
})

test('the page asks for the period and what is planned after it', async () => {
  const asked = stub()
  show()
  expect(await screen.findByText('Nothing in this period.')).toBeInTheDocument()
  const timeline = asked.find((request) => request.path === '/timeline')
  const since = new Date(timeline?.query.get('since') ?? '').getTime()
  const until = new Date(timeline?.query.get('until') ?? '').getTime()
  expect(Math.round((until - since) / DAY)).toBe(180)
  fireEvent.click(screen.getByRole('button', { name: '30 days' }))
  await waitFor(() => expect(asked.filter((request) => request.path === '/timeline')).toHaveLength(2))
})

test('mood, a body series and what happened are shown together', async () => {
  stub({
    entries: [
      entry('source', 'A session', { sub_kind: 'therapy_session', at: ago(20) }),
      entry('regimen_changed', 'Inventol', { detail: 'one tablet → two tablets', at: ago(12) }),
      entry('event', 'The move', { is_hypothesis: true, at: ago(8) }),
      entry('appointment', 'Therapy appointment', { at: new Date(Date.now() + 3 * DAY).toISOString() }),
    ],
    checkIns: [{ id: 'c1', at: ago(4), mood: 3, energy: 2, sleep_hours: null, sleep_quality: null, tags: [], note_source_id: null }],
    list: [series('sleep_hours', 'Sleep', { unit: 'h' }), series('steps', 'Steps', { visible: false })],
  })
  show()
  expect(await screen.findByRole('img', { name: /^Mood and energy from/ })).toBeInTheDocument()
  // The first series that is switched on is drawn until the owner chooses.
  expect(await screen.findByRole('img', { name: /^Sleep from/ })).toBeInTheDocument()
  expect(screen.queryByRole('img', { name: /^Steps from/ })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Steps' }))
  expect(await screen.findByRole('img', { name: /^Steps from/ })).toBeInTheDocument()

  // The change of dose is marked on all three charts, and said in words under each.
  const marked = await screen.findAllByRole('list', { name: 'Marked on the chart' })
  expect(marked).toHaveLength(3)
  for (const list of marked) expect(list).toHaveTextContent('Dose changed: Inventol, one tablet → two tablets')

  const coming = screen.getByRole('list', { name: 'Coming up' })
  expect(within(coming).getAllByRole('listitem')).toHaveLength(1)
  const past = screen.getAllByRole('listitem').filter((item) => item.hasAttribute('data-kind') && !coming.contains(item))
  // Newest first.
  expect(past.map((item) => item.getAttribute('data-kind'))).toEqual(['event', 'regimen_changed', 'source'])
  expect(past[0]).toHaveTextContent('Hypothesis')
  expect(past[1]).toHaveTextContent('one tablet → two tablets')
  expect(within(past[2] as HTMLElement).getByRole('link', { name: 'A session' })).toHaveAttribute('href', '/sources/source-1')
})

test('a sort of entry can be put away', async () => {
  stub({ entries: [entry('source', 'A session'), entry('regimen_started', 'Inventol', { at: ago(9) })] })
  show()
  await screen.findByText('A session')
  fireEvent.click(screen.getByRole('button', { name: 'Medication' }))
  expect(screen.queryByText('Inventol')).toBeNull()
  expect(screen.getByText('A session')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Medication' })).toHaveAttribute('aria-pressed', 'false')
})

test('a calendar is added by its address, read again on request, and its state is said plainly', async () => {
  expect(feedLine(feed({ status: 'waiting' }))).toBe('Being read')
  expect(feedLine(feed({ status: 'failed', error: 'not_a_calendar' }))).toMatch(/not a calendar/)
  expect(feedLine(feed({ status: 'failed', error: 'unexpected_error' }))).toBe('The calendar could not be read.')
  expect(feedLine(feed())).toMatch(/^Last read /)

  const asked = stub({
    feeds: [feed()],
    entries: [entry('calendar', 'An invented appointment', { date_only: false, ref_id: 'i1' })],
  })
  show()
  const calendars = await screen.findByRole('list', { name: 'Your calendars' })
  expect(await within(calendars).findByText('Mine')).toBeInTheDocument()
  // A calendar entry is on the line, and leads nowhere.
  const row = screen.getByText('An invented appointment').closest('li') as HTMLElement
  expect(row).toHaveAttribute('data-kind', 'calendar')
  expect(within(row).queryByRole('link')).toBeNull()

  fireEvent.click(within(calendars).getByRole('button', { name: 'Read again' }))
  await waitFor(() => expect(asked.some((request) => request.path === '/calendar-feeds/f1/refresh')).toBe(true))

  const form = screen.getByRole('form', { name: 'Add a calendar' })
  fireEvent.change(within(form).getByLabelText('Calendar address'), { target: { value: 'webcal://calendar.invalid/a.ics' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Add this calendar' }))
  await waitFor(() => expect(asked.some((request) => request.method === 'POST' && request.path === '/calendar-feeds')).toBe(true))
  const sent = asked.find((request) => request.method === 'POST' && request.path === '/calendar-feeds')
  expect(sent?.body).toEqual({ url: 'webcal://calendar.invalid/a.ics', name: '' })
})
