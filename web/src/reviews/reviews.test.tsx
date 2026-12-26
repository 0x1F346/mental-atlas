import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { Insight, Schedule, TherapyFlag } from '../api/client'
import SchedulesSection from '../settings/SchedulesSection'
import { resetFlags } from '../therapy/flags'
import PeriodReviewPage from './PeriodReviewPage'
import ReviewsPage from './ReviewsPage'

afterEach(async () => {
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
  resetFlags()
})

const REVIEW: Insight = {
  id: 'r1',
  kind: 'weekly_review',
  source_id: null,
  period_from: '2026-03-02T06:00:00Z',
  period_to: '2026-03-09T06:00:00Z',
  written_at: '2026-03-09T06:00:01Z',
  model: null,
  held_back: 1,
  paragraphs: [
    {
      index: 0,
      text: '“dread” came up twice.',
      section: 'came_up',
      label: null,
      cited: [
        {
          kind: 'node',
          id: 'n1',
          text: 'dread',
          status_line: 'You said this',
          is_hypothesis: false,
        },
        {
          kind: 'statement',
          id: 's1',
          text: 'Dread again on Sunday night.',
          speaker_role: 'self',
          source_id: 'src1',
          segment_id: 'seg1',
          is_hypothesis: false,
        },
      ],
    },
    {
      index: 2,
      text: 'One thing to consider, a possible tension, a guess: wanting rest and fearing it.',
      section: 'consider',
      label: 'hypothesis',
      cited: [
        {
          kind: 'derived',
          id: 'd1',
          text: 'wanting rest and fearing it',
          status_line: 'A guess',
          is_hypothesis: true,
        },
      ],
    },
  ],
}

interface Sent {
  method: string
  path: string
  body: unknown
}

function stub(state: { reviews: Insight[]; building: boolean; flags: TherapyFlag[]; schedules: Schedule[] }) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      const json = { 'content-type': 'application/json' }
      const body = request.method === 'GET' ? null : await request.json().catch(() => null)
      sent.push({ method: request.method, path, body })
      let answer: unknown = null
      let status = 200
      if (path === '/reviews/seen') return new Response(null, { status: 204 })
      if (path === '/reviews' && request.method === 'POST') {
        state.building = true
        status = 202
        answer = { reviews: state.reviews, building: true }
      } else if (path === '/reviews') {
        answer = { reviews: state.reviews, building: state.building }
      } else if (path.startsWith('/insights/')) {
        answer = REVIEW
      } else if (path === '/therapy/flags' && request.method === 'PUT') {
        const put = body as { target_id: string; part: number }
        const made = {
          id: `f${put.part}`,
          target_kind: 'insight',
          target_id: put.target_id,
          part: put.part,
          note: '',
          created_at: '2026-03-09T07:00:00Z',
          text: 'A line',
          is_hypothesis: false,
          insight_kind: 'weekly_review',
        } as TherapyFlag
        state.flags.push(made)
        answer = made
      } else if (path === '/therapy/flags') {
        answer = { flags: state.flags }
      } else if (path.startsWith('/schedules/')) {
        const kind = path.split('/')[2]
        const change = body as { enabled: boolean }
        state.schedules = state.schedules.map((row) =>
          row.job_kind === kind ? { ...row, enabled: change.enabled } : row,
        )
        answer = state.schedules.find((row) => row.job_kind === kind)
      } else if (path === '/schedules') {
        answer = { schedules: state.schedules }
      }
      return new Response(JSON.stringify(answer), { status, headers: json })
    }),
  )
  return sent
}

const empty = () => ({
  reviews: [] as Insight[],
  building: false,
  flags: [] as TherapyFlag[],
  schedules: [] as Schedule[],
})

function show(at: string) {
  return render(
    <MemoryRouter initialEntries={[at]}>
      <Routes>
        <Route path="/reviews" element={<ReviewsPage />} />
        <Route path="/reviews/:reviewId" element={<PeriodReviewPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

test('the list names each review by its period, says nothing is sent, and marks them seen', async () => {
  const sent = stub({ ...empty(), reviews: [REVIEW] })
  show('/reviews')

  const link = await screen.findByRole('link', {
    name: /^Week to \d+ March 2026$|^Week to March \d+, 2026$/,
  })
  expect(link.getAttribute('href')).toBe('/reviews/r1')
  expect(screen.getByText(/are not sent anywhere/)).toBeTruthy()
  // Seen up to the newest review listed, so one made after this page loaded is still offered.
  await waitFor(() =>
    expect(sent.find((request) => request.path === '/reviews/seen')?.body).toEqual({ until: REVIEW.written_at }),
  )
})

test('with no review yet the page says when one is built, and one can be asked for', async () => {
  const sent = stub(empty())
  show('/reviews')

  expect(await screen.findByText(/There is no review yet/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Review the last month now' }))

  expect(await screen.findByRole('status')).toBeTruthy()
  expect(sent.find((request) => request.method === 'POST' && request.path === '/reviews')?.body).toEqual({
    kind: 'monthly_review',
  })
  expect(screen.queryByRole('button', { name: 'Review the last week now' })).toBeNull()
})

test('a review shows its parts, what each line rests on, a guess as a guess, and what is held back', async () => {
  stub(empty())
  show('/reviews/r1')

  const came = await screen.findByRole('region', { name: 'What came up' })
  expect(within(came).getByText('“dread” came up twice.')).toBeTruthy()
  expect(within(came).getByText('Rests on 2 things')).toBeTruthy()
  expect(within(came).getByText('Dread again on Sunday night.')).toBeTruthy()
  expect(within(came).getByRole('link', { name: 'Open in transcript' }).getAttribute('href')).toBe(
    '/sources/src1?quote=s1#segment-seg1',
  )
  expect(within(came).getByRole('link', { name: 'Open in atlas' }).getAttribute('href')).toBe('/atlas?node=n1')
  const consider = screen.getByRole('region', {
    name: 'One thing to consider',
  })
  expect(within(consider).getByText('Hypothesis')).toBeTruthy()
  expect(screen.queryByRole('region', { name: 'What changed' })).toBeNull()
  expect(screen.getByTestId('review-held-back').textContent).toContain('1 line is not shown')
})

test('a whole review becomes notes for therapy, one flag a line', async () => {
  const sent = stub(empty())
  show('/reviews/r1')

  fireEvent.click(await screen.findByRole('button', { name: 'Bring every line to therapy' }))

  expect(await screen.findByText('Every line is flagged for therapy.')).toBeTruthy()
  const puts = sent.filter((request) => request.method === 'PUT').map((request) => request.body)
  expect(puts).toEqual([
    { target_kind: 'insight', target_id: 'r1', part: 0 },
    { target_kind: 'insight', target_id: 'r1', part: 2 },
  ])
  expect(screen.getAllByRole('button', { name: 'Flagged for therapy: this line' })).toHaveLength(2)
})

test('the schedules can be switched, and one that is off shows no next time', async () => {
  const at = '2026-03-16T06:00:00Z'
  const sent = stub({
    ...empty(),
    schedules: [
      {
        job_kind: 'weekly_review',
        cron: '0 6 * * 1',
        enabled: true,
        next_run_at: at,
        last_run_at: null,
      },
      {
        job_kind: 'backup',
        cron: '15 3 * * *',
        enabled: false,
        next_run_at: at,
        last_run_at: null,
      },
    ],
  })
  render(<SchedulesSection />)

  const weekly = (await screen.findByLabelText('A review of the week')) as HTMLInputElement
  const backup = screen.getByLabelText('A backup of the database on this machine') as HTMLInputElement
  expect([weekly.checked, backup.checked]).toEqual([true, false])
  expect(screen.getAllByText(/Next:/)).toHaveLength(1)
  expect(screen.getByText(/Nothing is sent to you or to anyone/)).toBeTruthy()

  fireEvent.click(backup)

  await waitFor(() => expect(screen.getAllByText(/Next:/)).toHaveLength(2))
  expect(sent.find((request) => request.method === 'PATCH')).toEqual({
    method: 'PATCH',
    path: '/schedules/backup',
    body: { enabled: true },
  })
})
