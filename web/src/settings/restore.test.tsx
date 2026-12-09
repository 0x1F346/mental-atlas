import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import RestoreSection from './RestoreSection'

afterEach(() => vi.unstubAllGlobals())

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
const UPLOAD = { url: 'https://files.example/put-here', method: 'PUT', headers: { 'Content-Type': 'application/zip' }, expires_in: 300 }
const FILE = new File(['an invented export'], 'mental-atlas.zip', { type: 'application/zip' })

/** The API as a restore meets it. `jobs` are the answers to each question about the job. */
function stub(jobs: { status: string; error: string | null }[], begin: () => Response = () => json({ id: 'i1', upload: UPLOAD }, 201)) {
  const requests: string[] = []
  let asked = 0
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request | string, init?: RequestInit) => {
      if (typeof input === 'string') {
        requests.push(`${init?.method} ${input}`)
        return new Response(null, { status: 200 })
      }
      const path = new URL(input.url).pathname
      requests.push(`${input.method} ${path}`)
      if (path.endsWith('/imports')) return begin()
      if (path.endsWith('/complete')) return json({ id: 'j1', status: 'queued', error: null }, 202)
      return json({ id: 'j1', ...jobs[Math.min(asked++, jobs.length - 1)] })
    }),
  )
  return requests
}

function choose() {
  fireEvent.change(screen.getByLabelText('Export file'), { target: { files: [FILE] } })
}

test('nothing can be restored until a file is chosen', () => {
  stub([])
  render(<RestoreSection />)
  expect(screen.getByRole('button', { name: 'Restore' })).toBeDisabled()
  choose()
  expect(screen.getByRole('button', { name: 'Restore' })).toBeEnabled()
})

test('the file goes straight to storage, then the worker restores it', async () => {
  const requests = stub([{ status: 'running', error: null }, { status: 'succeeded', error: null }])
  render(<RestoreSection />)
  choose()
  fireEvent.click(screen.getByRole('button', { name: 'Restore' }))
  expect(await screen.findByRole('button', { name: 'Restoring…' })).toBeDisabled()
  expect(await screen.findByRole('status', {}, { timeout: 5000 })).toHaveTextContent('Restored.')
  expect(requests.slice(0, 3)).toEqual([
    'POST /api/v1/imports',
    'PUT https://files.example/put-here',
    'POST /api/v1/imports/i1/complete',
  ])
})

test('a space that holds something says so before any file is sent', async () => {
  const requests = stub([], () => json({ error: { code: 'not_empty', message: 'No.' } }, 409))
  render(<RestoreSection />)
  choose()
  fireEvent.click(screen.getByRole('button', { name: 'Restore' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('This space already holds something.')
  expect(requests).toEqual(['POST /api/v1/imports'])
})

test('a restore the worker refused says why in plain words', async () => {
  stub([{ status: 'failed', error: 'schema_mismatch' }])
  render(<RestoreSection />)
  choose()
  fireEvent.click(screen.getByRole('button', { name: 'Restore' }))
  expect(await screen.findByRole('alert', {}, { timeout: 5000 })).toHaveTextContent('written by a different version')
  expect(screen.getByRole('button', { name: 'Restore' })).toBeEnabled()
})
