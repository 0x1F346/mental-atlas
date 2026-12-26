import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import MapSearch, { type SearchHit } from './MapSearch'

function hit(id: string, more: Partial<SearchHit> = {}): SearchHit {
  return {
    id,
    type: 'person',
    kind: null,
    name: id,
    status: 'stated',
    status_line: 's',
    is_hypothesis: false,
    labels: {},
    matched: 'name',
    alias: null,
    ...more,
  }
}

afterEach(() => vi.unstubAllGlobals())

function stubSearch(hits: SearchHit[]) {
  const asked: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request) => {
      // The words go in the body: an address is printed by access logs (rule 9).
      expect(new URL(input.url).search).toBe('')
      asked.push(((await input.json()) as { q: string }).q)
      return new Response(JSON.stringify(hits), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  return asked
}

test('typing finds concepts, reports them, and says why each matched', async () => {
  const asked = stubSearch([hit('Dana'), hit('my manager', { matched: 'alias', alias: 'Dana R' })])
  const onResults = vi.fn()
  render(<MapSearch onResults={onResults} onSelect={vi.fn()} />)
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search the atlas' }), { target: { value: ' dana ' } })
  await waitFor(() => expect(screen.getByTestId('search-count')).toHaveTextContent('2 found'))
  expect(asked).toEqual(['dana'])
  expect(onResults).toHaveBeenLastCalledWith([expect.objectContaining({ id: 'Dana' }), expect.objectContaining({ id: 'my manager' })])
  expect(screen.getByRole('button', { name: /my manager.*also called Dana R/ })).toBeInTheDocument()
})

test('Enter steps through the matches, and a match can be picked directly', async () => {
  stubSearch([hit('Ana'), hit('Bea')])
  const onSelect = vi.fn()
  render(<MapSearch onResults={vi.fn()} onSelect={onSelect} />)
  const box = screen.getByRole('searchbox', { name: 'Search the atlas' })
  fireEvent.change(box, { target: { value: 'a' } })
  await waitFor(() => expect(screen.getByTestId('search-count')).toBeInTheDocument())
  const form = screen.getByRole('search')
  fireEvent.submit(form)
  fireEvent.submit(form)
  fireEvent.submit(form)
  fireEvent.click(screen.getByRole('button', { name: /Bea/ }))
  expect(onSelect.mock.calls).toEqual([['Ana'], ['Bea'], ['Ana'], ['Bea']])
})

test('clearing the box stops lighting anything, and nothing found says so', async () => {
  stubSearch([])
  const onResults = vi.fn()
  render(<MapSearch onResults={onResults} onSelect={vi.fn()} />)
  const box = screen.getByRole('searchbox', { name: 'Search the atlas' })
  fireEvent.change(box, { target: { value: 'zzz' } })
  await waitFor(() => expect(screen.getByTestId('search-count')).toHaveTextContent('Nothing found'))
  fireEvent.change(box, { target: { value: '' } })
  await waitFor(() => expect(onResults).toHaveBeenLastCalledWith(null))
  expect(screen.queryByTestId('search-count')).not.toBeInTheDocument()
})
