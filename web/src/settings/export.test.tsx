import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import type { ExportProfile, ExportRecord } from '../api/client'
import ExportSection, { fileSize } from './ExportSection'

afterEach(() => vi.unstubAllGlobals())

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })

const PROFILES: ExportProfile[] = [
  { key: 'values_needs_traits', name: 'Values, needs and traits', about: 'What matters to you.' },
  { key: 'whole_map', name: 'The whole atlas', about: 'Every kind of thing in your atlas.' },
]

const READY: ExportRecord = {
  id: 'e1',
  kind: 'full',
  profile: null,
  profile_name: null,
  include_quotes: false,
  include_people: false,
  status: 'done',
  error: null,
  requested_at: '2026-03-01T09:30:00Z',
  finished_at: '2026-03-01T09:31:00Z',
  bytes: 5 * 1024 * 1024,
  has_file: true,
  download_url: null,
}
const REPLACED: ExportRecord = { ...READY, id: 'e0', has_file: false }
const FAILED: ExportRecord = { ...READY, id: 'e9', status: 'failed', error: 'unexpected_error', bytes: null, has_file: false }

/** Answers the list with each of `lists` in turn, staying on the last. */
function stub(lists: ExportRecord[][], more: (request: Request) => Response | undefined = () => undefined) {
  const requests: string[] = []
  let asked = 0
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname
      requests.push(`${request.method} ${path}`)
      const special = more(request)
      if (special) return special
      if (path.endsWith('/export-profiles')) return json(PROFILES)
      if (request.method === 'GET' && path.endsWith('/exports')) {
        return json(lists[Math.min(asked++, lists.length - 1)])
      }
      return json({ error: { code: 'unexpected', message: 'Not stubbed.' } }, 500)
    }),
  )
  return requests
}

test('sizes are said in words a person uses', () => {
  expect(fileSize(900)).toBe('900 bytes')
  expect(fileSize(20 * 1024)).toBe('20 KB')
  expect(fileSize(5.5 * 1024 * 1024)).toBe('5.5 MB')
  expect(fileSize(3 * 1024 * 1024 * 1024)).toBe('3.0 GB')
})

test('each export says how it stands, and only one with a file can be downloaded', async () => {
  stub([[READY, REPLACED, FAILED]])
  render(<ExportSection />)
  const rows = within(await screen.findByRole('list', { name: 'Exports' })).getAllByRole('listitem')
  expect(rows).toHaveLength(3)
  expect(rows[0]).toHaveTextContent('Everything.')
  expect(rows[0]).toHaveTextContent('Ready, 5.0 MB.')
  expect(within(rows[0] as HTMLElement).getByRole('button', { name: 'Download' })).toBeInTheDocument()
  expect(rows[1]).toHaveTextContent('Replaced by a later export.')
  expect(within(rows[1] as HTMLElement).queryByRole('button')).toBeNull()
  expect(rows[2]).toHaveTextContent('Could not be written.')
})

test('asking for an export shows it being written, then ready', async () => {
  const writing: ExportRecord = { ...READY, status: 'running', bytes: null, has_file: false, finished_at: null }
  const requests = stub([[], [writing], [READY]], (request) =>
    request.method === 'POST' ? json({ ...writing, status: 'queued' }, 202) : undefined,
  )
  render(<ExportSection />)
  fireEvent.click(await screen.findByRole('button', { name: 'Export everything' }))
  expect(await screen.findByText('Being written…')).toBeInTheDocument()
  // While it is being written, a second one cannot be asked for.
  expect(screen.getByRole('button', { name: 'Writing the export…' })).toBeDisabled()
  expect(await screen.findByText('Ready, 5.0 MB.', {}, { timeout: 4000 })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Export everything' })).toBeEnabled()
  expect(requests).toContain('POST /api/v1/exports')
})

test('download asks for a fresh link and follows it', async () => {
  const open = vi.fn()
  vi.stubGlobal('open', open)
  stub([[READY]], (request) =>
    request.url.endsWith('/exports/e1') ? json({ ...READY, download_url: 'https://files.example/archive.zip' }) : undefined,
  )
  render(<ExportSection />)
  fireEvent.click(await screen.findByRole('button', { name: 'Download' }))
  await vi.waitFor(() => expect(open).toHaveBeenCalledWith('https://files.example/archive.zip', '_self'))
})

test('an export that cannot be started says why', async () => {
  stub([[]], (request) =>
    request.method === 'POST'
      ? json({ error: { code: 'export_in_progress', message: 'An export is already being written.' } }, 409)
      : undefined,
  )
  render(<ExportSection />)
  fireEvent.click(await screen.findByRole('button', { name: 'Export everything' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('An export is already being written.')
})

test('a curated export leaves out quotes and people unless they are chosen', async () => {
  const bodies: unknown[] = []
  const curated: ExportRecord = {
    ...READY,
    id: 'c1',
    kind: 'curated',
    profile: 'whole_map',
    profile_name: 'The whole atlas',
    include_people: true,
  }
  stub([[], [curated]], (request) => {
    if (request.method !== 'POST') return undefined
    void request.json().then((body) => bodies.push(body))
    return json({ ...curated, status: 'queued' }, 202)
  })
  render(<ExportSection />)
  const part = await screen.findByLabelText('Part')
  expect(part).toHaveValue('values_needs_traits')
  expect(screen.getByLabelText('Include quotes')).not.toBeChecked()
  expect(screen.getByLabelText('Include other people')).not.toBeChecked()

  fireEvent.click(screen.getByRole('button', { name: 'Export this part' }))
  await vi.waitFor(() => expect(bodies).toHaveLength(1))
  expect(bodies[0]).toEqual({
    kind: 'curated',
    profile: 'values_needs_traits',
    include_quotes: false,
    include_people: false,
  })

  fireEvent.change(part, { target: { value: 'whole_map' } })
  expect(screen.getByText('Every kind of thing in your atlas.')).toBeInTheDocument()
  fireEvent.click(screen.getByLabelText('Include other people'))
  fireEvent.click(screen.getByRole('button', { name: 'Export this part' }))
  await vi.waitFor(() => expect(bodies).toHaveLength(2))
  expect(bodies[1]).toEqual({ kind: 'curated', profile: 'whole_map', include_quotes: false, include_people: true })
  // The log says what each export held and what was chosen for it.
  expect(await screen.findByText('The whole atlas, no quotes, with other people.')).toBeInTheDocument()
})
