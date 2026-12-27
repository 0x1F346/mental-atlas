import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import SourcesPage from './SourcesPage'

function source(index: number, more: object = {}) {
  return { id: `s${index}`, kind: 'journal', title: `Invented page ${index}`, occurred_at: '2026-04-02T09:00:00Z', status: 'ready', duration_ms: null, ...more }
}

afterEach(() => vi.unstubAllGlobals())

test('the list is a page at a time, and is found in by title and kind', async () => {
  const rows = [
    ...Array.from({ length: 14 }, (_, index) => source(index)),
    source(20, { kind: 'therapy_session', title: 'Invented session' }),
    source(21, { status: 'needs_review', title: 'Waiting one' }),
  ]
  vi.stubGlobal('fetch', vi.fn(async () => Response.json(rows)))
  render(
    <MemoryRouter initialEntries={['/sources']}>
      <SourcesPage />
    </MemoryRouter>,
  )
  const list = await screen.findByRole('region', { name: 'In your atlas' })
  expect(within(list).getAllByRole('listitem')).toHaveLength(12)
  expect(within(screen.getByRole('region', { name: 'On its way' })).getByRole('link')).toHaveTextContent('Waiting one')
  // Reading is one page and adding another.
  expect(screen.queryByRole('form')).toBeNull()
  expect(screen.getByRole('link', { name: 'Add a source' })).toHaveAttribute('href', '/sources/new')

  fireEvent.click(screen.getByRole('button', { name: 'Next page of sources' }))
  expect(within(list).getAllByRole('listitem')).toHaveLength(3)
  fireEvent.change(screen.getByLabelText('Find a source by its title'), { target: { value: 'page 1' } })
  expect(within(list).getAllByRole('listitem')).toHaveLength(5)
  fireEvent.change(screen.getByLabelText('Kind of source'), { target: { value: 'therapy_session' } })
  expect(screen.getByText('No source fits that.')).toBeInTheDocument()
})
