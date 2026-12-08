import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import MoodChart from './MoodChart'

afterEach(() => vi.unstubAllGlobals())

const HOUR = 3_600_000

function checkIn(id: string, hoursAgo: number, mood: number, energy: number, extra: object = {}) {
  return {
    id,
    at: new Date(Date.now() - hoursAgo * HOUR).toISOString(),
    mood,
    energy,
    sleep_hours: null,
    sleep_quality: null,
    tags: [],
    note_source_id: null,
    ...extra,
  }
}

function stubCheckIns(rows: unknown[]) {
  const asked: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      asked.push(new URL(request.url))
      return new Response(JSON.stringify({ check_ins: rows, tags: [] }), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      })
    }),
  )
  return asked
}

test('each check-in is one point on each line, and days without one are not drawn', async () => {
  // Three check-ins with a gap of ten days between the first two, newest first as the API gives them.
  stubCheckIns([checkIn('c', 2, 4, 3), checkIn('b', 30, 2, 2), checkIn('a', 270, 3, 5)])
  const { container } = render(<MoodChart />)
  const chart = await screen.findByRole('img', { name: /^Mood and energy from / })
  expect(chart).toHaveAccessibleName(/each from 1 \(lowest\) to 5 \(highest\)/)
  for (const key of ['mood', 'energy']) {
    const group = container.querySelector(`[data-series="${key}"]`)
    expect(group?.querySelectorAll('.chart-mark')).toHaveLength(3)
    // One unbroken line through the points there are: no gap, no marker for a missing day.
    expect(group?.querySelector('.chart-line')?.getAttribute('d')?.match(/M/g)).toHaveLength(1)
  }
  // Two series, so a legend names them; the axis is the scale the owner tapped.
  const legend = screen.getByRole('list', { name: 'Series' })
  expect(within(legend).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Energy', 'Mood'])
  expect([...container.querySelectorAll('.chart-tick')].slice(0, 5).map((tick) => tick.textContent)).toEqual([
    '1',
    '2',
    '3',
    '4',
    '5',
  ])
  // Nothing on it counts check-ins, days or a run of them (rule 17).
  expect(container.textContent).not.toMatch(/streak|in a row|missed|check-ins?\b.*\d|\d+ of \d+/i)
})

test('the arrow keys step through the check-ins and one readout gives both values', async () => {
  stubCheckIns([checkIn('b', 2, 4, 2), checkIn('a', 30, 1, 5)])
  render(<MoodChart />)
  const chart = await screen.findByRole('img', { name: /^Mood and energy/ })
  expect(screen.queryByRole('status')).toBeNull()
  fireEvent.keyDown(chart, { key: 'ArrowRight' })
  expect(screen.getByRole('status')).toHaveTextContent('1 · Very low')
  expect(screen.getByRole('status')).toHaveTextContent('5 · Full')
  fireEvent.keyDown(chart, { key: 'ArrowRight' })
  expect(screen.getByRole('status')).toHaveTextContent('4 · Good')
  expect(screen.getByRole('status')).toHaveTextContent('2 · Low')
  fireEvent.keyDown(chart, { key: 'Escape' })
  expect(screen.queryByRole('status')).toBeNull()
})

test('every value is also in a table', async () => {
  stubCheckIns([checkIn('b', 2, 4, 2, { sleep_hours: 6.5, tags: ['work', 'calm'] }), checkIn('a', 30, 1, 5)])
  render(<MoodChart />)
  await screen.findByRole('img', { name: /^Mood and energy/ })
  const rows = within(screen.getByRole('table')).getAllByRole('row')
  expect(rows).toHaveLength(3)
  expect(within(rows[1] as HTMLElement).getAllByRole('cell').map((cell) => cell.textContent)).toEqual([
    '4',
    '2',
    '6.5 h',
    'work, calm',
  ])
})

test('a period with nothing in it says so and blames nobody', async () => {
  stubCheckIns([])
  render(<MoodChart />)
  expect(await screen.findByText('Nothing checked in during this period.')).toBeInTheDocument()
  expect(screen.queryByRole('img')).toBeNull()
})

test('the period can be changed, and the check-ins are asked for again', async () => {
  const asked = stubCheckIns([checkIn('a', 30, 3, 3)])
  render(<MoodChart />)
  await screen.findByRole('img', { name: /^Mood and energy/ })
  expect(screen.getByRole('button', { name: '30 days' })).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(screen.getByRole('button', { name: '90 days' }))
  await waitFor(() => expect(asked).toHaveLength(2))
  const since = (url: URL) => Date.now() - new Date(url.searchParams.get('since') ?? '').getTime()
  expect(Math.round(since(asked[0] as URL) / (24 * HOUR))).toBe(30)
  expect(Math.round(since(asked[1] as URL) / (24 * HOUR))).toBe(90)
})
