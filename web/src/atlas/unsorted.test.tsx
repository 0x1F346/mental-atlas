import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import type { UnsortedGroup, UnsortedItem } from '../api/client'
import UnsortedPage from './UnsortedPage'

function item(id: string, more: Partial<UnsortedItem> = {}): UnsortedItem {
  return {
    id,
    name: id,
    description: null,
    reason: 'No type for a place.',
    evidence_count: 1,
    source_count: 1,
    first_seen_at: '2026-01-05T09:00:00Z',
    last_seen_at: '2026-01-05T09:00:00Z',
    ...more,
  }
}

const GROUPS: UnsortedGroup[] = [
  { suggested_type: 'Place', known_type: null, items: [item('the allotment', { evidence_count: 2, source_count: 2 }), item('the old flat')] },
  { suggested_type: 'Feeling', known_type: 'feeling', items: [item('worry', { reason: 'Failed validation: invalid_attributes' })] },
  { suggested_type: '', known_type: null, items: [item('the thing', { reason: '' })] },
]

function stub(groups: UnsortedGroup[]) {
  const asked: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace('/api/v1', '')
      asked.push(path)
      const answer =
        path === '/unsorted'
          ? groups
          : {
              target_kind: 'node',
              target_id: 'the allotment',
              title: 'the allotment',
              status: 'stated',
              status_line: 'Stated: you have said this yourself.',
              is_hypothesis: false,
              items: [
                {
                  id: 'q1',
                  stance: 'supports',
                  basis: 'explicit',
                  statement_id: 'st1',
                  quote: 'An invented line about the allotment.',
                  text: 'An invented line about the allotment.',
                  kind: 'report',
                  speaker_role: 'self',
                  said_at: '2026-01-05T09:00:00Z',
                  start_ms: null,
                  end_ms: null,
                  segment_id: 'seg1',
                  source_id: 'src1',
                  source_title: 'Invented session one',
                  source_occurred_at: '2026-01-05T09:00:00Z',
                  audio_media_id: null,
                },
              ],
            }
      return new Response(JSON.stringify(answer), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  return asked
}

afterEach(() => vi.unstubAllGlobals())

function show() {
  render(
    <MemoryRouter>
      <UnsortedPage />
    </MemoryRouter>,
  )
}

test('misfits are grouped by the type suggested for them, each with its reason and its quotes', async () => {
  const asked = stub(GROUPS)
  show()
  const places = await screen.findByRole('region', { name: 'Place' })
  expect(within(places).getByRole('heading', { level: 2 })).toHaveTextContent('Place2')
  const allotment = within(places).getByRole('article', { name: 'the allotment' })
  expect(within(allotment).getByText('Why it fitted nothing: No type for a place.')).toBeInTheDocument()
  expect(within(allotment).getByText('2 quotes from 2 sources')).toBeInTheDocument()
  expect(within(places).getByText('1 quote from 1 source')).toBeInTheDocument()

  // A type the atlas already has is said to be one: nothing is lacking there.
  const feelings = screen.getByRole('region', { name: 'Feeling' })
  expect(within(feelings).getByText(/The atlas already has the type Feeling\./)).toBeInTheDocument()
  expect(within(places).queryByText(/already has the type/)).toBeNull()
  const untyped = screen.getByRole('region', { name: 'No type suggested' })
  expect(within(untyped).queryByText(/Why it fitted nothing/)).toBeNull()

  expect(asked).toEqual(['/unsorted'])
  fireEvent.click(within(allotment).getByRole('button', { name: 'Show the quotes' }))
  const quotes = await within(allotment).findByRole('list', { name: 'Quotes behind the allotment' })
  expect(within(quotes).getByText('“An invented line about the allotment.”')).toBeInTheDocument()
  expect(within(quotes).getByRole('link', { name: /Open in transcript/ })).toHaveAttribute('href', '/sources/src1?quote=st1#segment-seg1')
  expect(asked).toContain('/unsorted/the allotment/evidence'.replace(' ', '%20'))
})

test('an empty tray says so', async () => {
  stub([])
  show()
  expect(await screen.findByText('Nothing is unsorted.')).toBeInTheDocument()
})
