import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, test, vi } from 'vitest'

import CosmosMapRenderer from './CosmosMapRenderer'
import MapPage from './MapPage'
import { withConstellations } from './testMap'
import type { Landmark, MapDocument } from './types'

function landmark(id: string, x: number, y: number, more: Partial<Landmark> = {}): Landmark {
  return {
    id,
    type: 'feeling',
    kind: null,
    name: id,
    x,
    y,
    life_area: 'work',
    status: 'stated',
    status_line: 'Stated: you have said this yourself.',
    is_hypothesis: false,
    noticed_by: ['self'],
    evidence_count: 1,
    first_seen_at: '2026-01-12T10:00:00Z',
    last_seen_at: '2026-01-12T10:00:00Z',
    is_self: false,
    source_ids: ['s1'],
    labels: {},
    echoes: [],
    chapters: [],
    placed_by: 'none',
    ...more,
  }
}

const GUESS = {
  status: 'hypothesis',
  status_line: 'Hypothesis: nobody has said this directly.',
  is_hypothesis: true,
} as const

const MAP: MapDocument = withConstellations({
  chapters: { birth_year: null, adolescence_from: 13, adulthood_from: 18 },
  links: [],
  layout_version: 2,
  unsorted_count: 0,
  size: 1000,
  regions: [
    { key: 'work', name: 'Work', anchor: [300, 300], polygon: [[200, 200], [500, 200], [500, 500], [200, 500]], light: 0.5 },
  ],
  landmarks: [
    landmark('dread', 300, 300),
    landmark('going quiet', 360, 300, { type: 'behaviour' }),
    landmark('relief', 360, 380),
    landmark('stray', 460, 460),
  ],
  territories: [
    {
      id: 't1',
      name: 'Around reviews',
      life_area: 'work',
      colour: 1,
      ...GUESS,
      member_ids: ['dread', 'going quiet', 'relief'],
      polygon: [[280, 280], [380, 280], [380, 400], [280, 400]],
      anchor: [330, 280],
    },
  ],
  markers: [
    { id: 'm1', kind: 'tension', name: 'dread and relief', ...GUESS, node_ids: ['dread', 'relief'], x: 330, y: 340 },
    {
      id: 'm2',
      kind: 'blind_spot',
      name: 'stray',
      status: 'observed',
      status_line: 'Observed: your therapist has said this; you have not.',
      is_hypothesis: false,
      node_ids: ['stray'],
      x: 460,
      y: 460,
    },
  ],
  routes: [
    { id: 'p1', name: 'dread, then going quiet, then relief', ...GUESS, step_ids: ['dread', 'going quiet', 'relief'], event_count: 2 },
  ],
})

function renderMap(props: Partial<Parameters<typeof CosmosMapRenderer>[0]> = {}) {
  return render(
    <CosmosMapRenderer
      document={MAP}
      hiddenIds={new Set()}
      selectedNodeId={null}
      selectedEdgeId={null}
      lines={[]}
      onSelectNode={vi.fn()}
      onSelectEdge={vi.fn()}
      {...props}
    />,
  )
}

test('a theme is a constellation of its members, and says that nobody stated it', () => {
  const { container } = renderMap()
  const theme = container.querySelector('[data-theme]')
  expect(theme).toHaveAttribute('data-theme', 't1')
  expect(theme).toHaveClass('constellation', 'status-hypothesis')
  expect(theme).toHaveAccessibleName('Constellation: Around reviews (hypothesis), 3 runes')
})

test('with themes switched off the constellation stays, named after the rune in its middle', () => {
  const { container } = renderMap({ hideTerritories: true })
  expect(container.querySelector('[data-theme]')).toBeNull()
  const plain = container.querySelector('.constellation')
  expect(plain).toHaveAccessibleName('Constellation: Around dread, 3 runes')
  expect(plain).not.toHaveClass('status-hypothesis')
})

test('a pattern is a sign on its way, named with its label', () => {
  const { container } = renderMap()
  const route = screen.getByRole('button', { name: 'Pattern: dread, then going quiet, then relief (hypothesis)' })
  expect(container.querySelector('.route')).toHaveAttribute('data-route', 'p1')
  fireEvent(route, Object.assign(new MouseEvent('pointermove', { bubbles: true }), { pointerId: 1, pointerType: 'mouse' }))
  const box = container.querySelector('.sky-words')
  expect(box).toHaveClass('shown')
  expect(box).toHaveTextContent('Pattern: dread, then going quiet, then relief HypothesisSeems to repeat')
})

test('a route with a hidden step is not drawn, and a theme goes when fewer than two members are left', () => {
  const { container, rerender } = renderMap({ hiddenIds: new Set(['relief']) })
  expect(container.querySelector('.route')).toBeNull()
  expect(container.querySelector('[data-theme]')).toHaveAccessibleName(/2 runes/)
  rerender(
    <CosmosMapRenderer
      document={MAP}
      hiddenIds={new Set(['dread', 'relief'])}
      selectedNodeId={null}
      selectedEdgeId={null}
      lines={[]}
      onSelectNode={vi.fn()}
      onSelectEdge={vi.fn()}
    />,
  )
  expect(container.querySelector('.constellation')).toBeNull()
  // The one that is left is still a rune.
  expect(screen.getByRole('button', { name: 'Behaviour: going quiet (stated)' })).toBeInTheDocument()
})

test('a map without themes or patterns draws neither', () => {
  const { container } = renderMap({ document: { ...MAP, territories: [], routes: [] } })
  expect(container.querySelector('[data-theme], .route')).toBeNull()
})

test('tensions and blind spots are marked with their labels and can be chosen', () => {
  const onSelectDerived = vi.fn()
  renderMap({ onSelectDerived, selectedDerivedId: 'm2' })
  const tension = screen.getByRole('button', { name: 'Tension: dread and relief (hypothesis)' })
  const spot = screen.getByRole('button', { name: 'Blind spot: stray (observed)' })
  expect(tension).toHaveClass('marker-tension', 'status-hypothesis')
  expect(tension).not.toHaveClass('beside')
  // At its one concept, a marker sits beside the landmark.
  expect(spot).toHaveClass('marker-blind_spot', 'beside', 'selected')
  expect(spot).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(tension)
  expect(onSelectDerived).toHaveBeenLastCalledWith('tension', 'm1')
  fireEvent.click(screen.getByRole('button', { name: 'Pattern: dread, then going quiet, then relief (hypothesis)' }))
  expect(onSelectDerived).toHaveBeenLastCalledWith('pattern', 'p1')
})

test('a marker goes when a concept it rests on is hidden, or when markers are switched off', () => {
  const { container, unmount } = renderMap({ hiddenIds: new Set(['relief']) })
  expect(container.querySelector('[data-marker="m1"]')).toBeNull()
  expect(container.querySelector('[data-marker="m2"]')).not.toBeNull()
  unmount()
  expect(renderMap({ hideMarkers: true }).container.querySelector('.marker')).toBeNull()
})

const TENSION = {
  id: 'm1',
  name: 'dread and relief',
  ...GUESS,
  found_at: null,
  sides: [
    { id: 'dread', type: 'feeling', kind: null, name: 'dread', status: 'stated', status_line: 'Stated: you have said this yourself.', is_hypothesis: false, labels: {} },
    { id: 'relief', type: 'feeling', kind: null, name: 'relief', status: 'stated', status_line: 'Stated: you have said this yourself.', is_hypothesis: false, labels: {} },
  ],
  edge_id: null,
}

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return { ...actual, api: { GET: vi.fn(), POST: vi.fn(), PUT: vi.fn() } }
})

test('themes and patterns can be switched off from the toolbar', async () => {
  const { api } = await import('../api/client')
  vi.mocked(api.GET).mockImplementation(((path: string) =>
    Promise.resolve({ data: path === '/api/v1/map' ? MAP : path === '/api/v1/tensions' ? [TENSION] : [], response: new Response() })) as never)
  const { container } = render(
    <MemoryRouter>
      <MapPage />
    </MemoryRouter>,
  )
  fireEvent.click(await screen.findByRole('button', { name: /^Filters/ }))
  const group = screen.getByRole('group', { name: 'Inferred' })
  const themes = within(group).getByRole('button', { name: 'Themes · 1' })
  const patterns = within(group).getByRole('button', { name: 'Patterns · 1' })
  expect(themes).toHaveAttribute('aria-pressed', 'true')
  expect(container.querySelector('[data-theme]')).not.toBeNull()
  fireEvent.click(themes)
  await waitFor(() => expect(container.querySelector('[data-theme]')).toBeNull())
  expect(container.querySelector('button.route')).not.toBeNull()
  fireEvent.click(patterns)
  await waitFor(() => expect(container.querySelector('button.route')).toBeNull())

  // Choosing a marker opens its card, lights what it rests on, and leads to the quotes.
  const map = screen.getByRole('group', { name: 'Map of your atlas' })
  fireEvent.click(within(map).getByRole('button', { name: 'Tension: dread and relief (hypothesis)' }))
  const panel = await screen.findByRole('complementary', { name: 'Tension' })
  expect(await within(panel).findByTestId('status-line')).toHaveTextContent('Hypothesis:')
  expect(screen.getByRole('button', { name: 'Feeling: stray (stated)' })).toHaveClass('dimmed')
  expect(screen.getByRole('button', { name: 'Feeling: dread (stated)' })).not.toHaveClass('dimmed')
  fireEvent.click(within(panel).getByRole('button', { name: 'Close the panel' }))
  expect(screen.queryByRole('complementary', { name: 'Tension' })).toBeNull()
  fireEvent.click(within(group).getByRole('button', { name: 'Tensions and blind spots · 2' }))
  await waitFor(() => expect(container.querySelector('.marker')).toBeNull())
})

test('a constellation is opened by its address, and the owner names it and writes a note on it', async () => {
  const { api } = await import('../api/client')
  let map = MAP
  vi.mocked(api.GET).mockImplementation(((path: string) =>
    Promise.resolve({ data: path === '/api/v1/map' ? map : [], response: new Response() })) as never)
  vi.mocked(api.PUT).mockImplementation(((_path: string, sent: { body: { name: string | null; note: string | null } }) => {
    // As the server answers: the owner's name is the name everywhere, and the map carries it.
    const named = { ...(map.constellations[0] as MapDocument['constellations'][number]), name: sent.body.name ?? 'Around reviews', plain_name: sent.body.name ?? 'Around dread', owner_name: sent.body.name, note: sent.body.note }
    map = { ...map, constellations: [named] }
    return Promise.resolve({ data: named, response: new Response() })
  }) as never)
  render(
    <MemoryRouter initialEntries={['/atlas?constellation=t1']}>
      <MapPage />
    </MemoryRouter>,
  )
  // As from under one of Ljós's replies: the address opens the constellation itself.
  expect(await screen.findByRole('heading', { level: 2, name: 'Around reviews' })).toBeInTheDocument()
  expect(screen.getByText(/a theme nobody has named/)).toBeInTheDocument()

  // The sky reports where it is once it has gone there.
  await act(async () => {
    await new Promise((done) => setTimeout(done, 0))
  })
  fireEvent.click(screen.getByRole('button', { name: 'Name it, or write a note' }))
  const form = screen.getByRole('form', { name: 'Your words on this constellation' })
  fireEvent.change(within(form).getByLabelText('What you call it'), { target: { value: ' The review weeks ' } })
  fireEvent.change(within(form).getByLabelText('Your note'), { target: { value: 'An invented note.' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

  expect(await screen.findByRole('heading', { level: 2, name: 'The review weeks' })).toBeInTheDocument()
  expect(vi.mocked(api.PUT)).toHaveBeenCalledWith('/api/v1/map/constellations/{constellation_id}', {
    params: { path: { constellation_id: 't1' } },
    body: { name: 'The review weeks', note: 'An invented note.' },
  })
  expect(screen.getByLabelText('Your note')).toHaveTextContent('An invented note.')
  // Named by the owner, and still a grouping nobody said: the label stays.
  const head = screen.getByRole('heading', { level: 2, name: 'The review weeks' }).closest('header') as HTMLElement
  expect(head).toHaveTextContent('named by you')
  expect(within(head).getByText('Hypothesis')).toBeInTheDocument()

  // Escape leaves the writing and nothing else.
  fireEvent.click(screen.getByRole('button', { name: 'Change its name or note' }))
  fireEvent.keyDown(screen.getByLabelText('What you call it'), { key: 'Escape' })
  expect(screen.queryByRole('form', { name: 'Your words on this constellation' })).toBeNull()
  expect(screen.getByRole('heading', { level: 2, name: 'The review weeks' })).toBeInTheDocument()
})
