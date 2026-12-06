import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Source } from '../api/client'
import SourceEdit, { dayOf } from './SourceEdit'

const SOURCE = {
  id: 's1',
  kind: 'journal',
  title: 'Invented entry',
  occurred_at: new Date('2026-03-02T12:00:00').toISOString(),
  status: 'ready',
  language: null,
  created_at: '2026-03-02T12:00:00Z',
  stages: [],
} as unknown as Source

afterEach(() => vi.unstubAllGlobals())

function stubFetch() {
  const calls: { url: string; method: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request) => {
      calls.push({ url: input.url, method: input.method, body: await input.clone().json() })
      return new Response(JSON.stringify(SOURCE), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      })
    }),
  )
  return calls
}

describe('editing a source', () => {
  it('reads the local day of a timestamp', () => {
    expect(dayOf(new Date('2026-03-02T12:00:00').toISOString())).toBe('2026-03-02')
  })

  it('sends only the date when only the date changed, and says what follows', async () => {
    const calls = stubFetch()
    const onDone = vi.fn()
    render(<SourceEdit source={SOURCE} onDone={onDone} />)
    fireEvent.click(screen.getByRole('button', { name: 'Edit title or date' }))
    fireEvent.change(screen.getByLabelText('Date it happened'), { target: { value: '2026-05-20' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(onDone).toHaveBeenCalled())
    expect(calls).toHaveLength(1)
    const call = calls[0]
    if (!call) throw new Error('no request was sent')
    expect(call.method).toBe('PATCH')
    expect(call.url).toContain('/api/v1/sources/s1')
    const body = call.body as { title: string | null; occurred_at: string }
    expect(body.title).toBeNull()
    expect(dayOf(body.occurred_at)).toBe('2026-05-20')
    expect(screen.getByRole('status').textContent).toContain('extract again')
  })

  it('sends nothing when nothing changed', () => {
    const calls = stubFetch()
    render(<SourceEdit source={SOURCE} onDone={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Edit title or date' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(calls).toHaveLength(0)
  })
})
