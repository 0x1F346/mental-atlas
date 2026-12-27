import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { DeletedItem } from '../api/client'
import SettingsPage from '../settings/SettingsPage'
import DeletedPage from './DeletedPage'

vi.mock('../auth', () => ({ useAuth: () => ({ me: null, signOut: vi.fn() }) }))

const DREAD: DeletedItem = {
  kind: 'nodes',
  id: 'dread',
  title: 'dread',
  type: 'feeling',
  deleted_at: '2026-12-03T10:00:00Z',
  reason: 'over_reach',
  also_deleted: 3,
  source_id: null,
  source_title: null,
}

function stub(answer: (request: Request, index: number) => [number, unknown]) {
  const calls: Request[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      calls.push(request.clone())
      const [status, body] = answer(request, calls.length - 1)
      return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
    }),
  )
  return calls
}

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('the deleted list shows what went and restores it', async () => {
  let restored = false
  const calls = stub((request) => {
    if (request.url.endsWith('/restore')) {
      restored = true
      return [202, { id: 'job', status: 'queued', error: null }]
    }
    if (request.url.includes('/jobs/')) return [200, { id: 'job', status: 'succeeded', error: null }]
    return [200, restored ? [] : [DREAD]]
  })
  render(
    <MemoryRouter>
      <DeletedPage />
    </MemoryRouter>,
  )
  const item = await screen.findByRole('listitem')
  expect(within(item).getByText('Feeling')).toBeInTheDocument()
  expect(within(item).getByText(/Reads too much into it · 3 more went with it/)).toBeInTheDocument()
  fireEvent.click(within(item).getByRole('button', { name: 'Restore dread' }))
  expect(await screen.findByText('Nothing is deleted.', {}, { timeout: 2000 })).toBeInTheDocument()
  expect(calls.some((c) => c.method === 'POST' && c.url.endsWith('/api/v1/nodes/dread/restore'))).toBe(true)
})

test('settings switch review per kind and purge only after a confirmation', async () => {
  const modes = { therapy_session: 'always', voice_note: 'always', journal: 'always', archive: 'always' }
  const calls = stub((request) => {
    if (request.url.endsWith('/settings') && request.method === 'PUT') {
      return [200, { review_modes: { ...modes, journal: 'off' } }]
    }
    if (request.url.endsWith('/settings')) return [200, { review_modes: modes }]
    if (request.url.endsWith('/auth/devices')) return [200, []]
    if (request.url.endsWith('/topics')) return [200, { areas: [], others: [] }]
    if (request.url.endsWith('/exports') || request.url.endsWith('/export-profiles')) return [200, []]
    if (request.url.endsWith('/purge')) return [202, { job_id: 'job', items: 1 }]
    if (request.url.includes('/jobs/')) return [200, { id: 'job', status: 'succeeded', error: null }]
    return [200, [DREAD]]
  })
  render(
    <MemoryRouter>
      <SettingsPage />
    </MemoryRouter>,
  )
  const journal = await screen.findByRole('checkbox', { name: 'Journal entry' })
  await vi.waitFor(() => expect(journal).toBeChecked())
  fireEvent.click(journal)
  await vi.waitFor(() => expect(journal).not.toBeChecked())
  const put = calls.find((c) => c.method === 'PUT')
  if (!put) throw new Error('no PUT')
  expect(await put.json()).toEqual({ review_modes: { journal: 'off' } })

  expect(screen.getByText('1 deleted item.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Purge deleted items' }))
  expect(calls.some((c) => c.url.endsWith('/purge'))).toBe(false)
  fireEvent.click(screen.getByRole('button', { name: 'Purge for good' }))
  expect(await screen.findByRole('status', {}, { timeout: 2000 })).toHaveTextContent('Purged.')
  expect(screen.getByText('Nothing is deleted.')).toBeInTheDocument()
})

test('a change the worker has not reached yet is shown as still queued, not as failed', async () => {
  stub((request) => {
    if (request.url.endsWith('/restore')) return [202, { id: 'job', status: 'queued', error: null }]
    if (request.url.includes('/jobs/')) return [200, { id: 'job', status: 'queued', error: null }]
    return [200, [DREAD]]
  })
  render(
    <MemoryRouter>
      <DeletedPage />
    </MemoryRouter>,
  )
  const item = await screen.findByRole('listitem')
  vi.useFakeTimers()
  fireEvent.click(within(item).getByRole('button', { name: 'Restore dread' }))
  await act(async () => {
    await vi.advanceTimersByTimeAsync(31_000)
  })
  expect(screen.getByText(/taking longer than usual\. The change is queued/)).toBeInTheDocument()
  expect(screen.queryByText(/could not be applied/)).not.toBeInTheDocument()
})
