import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import { mapOf } from '../map/testMap'
import type { MapDocument } from '../map/types'
import Hints from './Hints'
import HowPage from './HowPage'

afterEach(() => vi.unstubAllGlobals())

/** Answers the settings with these hints put away, and keeps what is saved. */
function stub(seen: string[] = [], status = 200) {
  const saved: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      if (request.method === 'PUT') saved.push(await request.json())
      return Response.json({ review_modes: {}, music: true, companion_framework: 'none', hints_seen: seen }, { status })
    }),
  )
  return saved
}

const empty = mapOf([])
const filled = {
  ...empty,
  landmarks: [{ id: 'n1', is_self: false }],
  constellations: [{ id: 'k1' }],
} as unknown as MapDocument

function show(atlas: MapDocument, waiting = 0) {
  render(
    <MemoryRouter>
      <Hints atlas={atlas} waiting={waiting} />
    </MemoryRouter>,
  )
}

const hint = () => screen.findByRole('complementary', { name: 'A hint' })

test('one thing at a time is explained, when it is there, and each only once', async () => {
  const saved = stub(['review'])
  show(filled, 2)
  expect(await hint()).toHaveTextContent('Each light is a rune')
  fireEvent.click(screen.getByRole('button', { name: 'Got it' }))
  expect(await hint()).toHaveTextContent('form a constellation')
  fireEvent.click(screen.getByRole('button', { name: 'Got it' }))
  expect(await hint()).toHaveTextContent('This is Ljós')
  fireEvent.click(screen.getByRole('button', { name: 'Got it' }))
  expect(screen.queryByRole('complementary')).toBeNull()
  await waitFor(() =>
    expect(saved).toEqual([
      { review_modes: {}, hints_seen: ['review', 'rune'] },
      { review_modes: {}, hints_seen: ['review', 'rune', 'constellation'] },
      { review_modes: {}, hints_seen: ['review', 'rune', 'constellation', 'ljos'] },
    ]),
  )
})

test('an empty atlas is not told about runes it does not have, and what waits in Review comes first', async () => {
  stub()
  show(empty, 1)
  expect(await hint()).toHaveTextContent('waits for you in Review')
  fireEvent.click(screen.getByRole('button', { name: 'Got it' }))
  // Ljós is introduced by the empty atlas itself: his hint waits for something to talk about.
  await waitFor(() => expect(screen.queryByRole('complementary', { name: 'A hint' })).toBeNull())
})

test('all of them can be put away at once', async () => {
  const saved = stub()
  show(filled)
  await hint()
  fireEvent.click(screen.getByRole('button', { name: 'No more hints' }))
  expect(screen.queryByRole('complementary')).toBeNull()
  await waitFor(() =>
    expect(saved).toEqual([{ review_modes: {}, hints_seen: ['review', 'rune', 'constellation', 'ljos'] }]),
  )
})

test('How this works has the legend, and brings the hints back', async () => {
  const saved = stub(['rune'])
  render(
    <MemoryRouter>
      <HowPage />
    </MemoryRouter>,
  )
  expect(screen.getByRole('note', { name: 'Legend' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Show the hints again' }))
  expect(await screen.findByRole('status')).toHaveTextContent('back on your atlas')
  expect(saved).toEqual([{ review_modes: {}, hints_seen: [] }])
})
