import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, test, vi } from 'vitest'

import { themeColour } from './appearance'
import MapPage from './MapPage'
import SvgMapRenderer, { routeArrows } from './SvgMapRenderer'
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
    ...more,
  }
}

const GUESS = {
  status: 'hypothesis',
  status_line: 'Hypothesis: nobody has said this directly.',
  is_hypothesis: true,
} as const

const MAP: MapDocument = {
  layout_version: 2,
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
  routes: [
    { id: 'p1', name: 'dread, then going quiet, then relief', ...GUESS, step_ids: ['dread', 'going quiet', 'relief'], event_count: 2 },
  ],
}

function renderMap(props: Partial<Parameters<typeof SvgMapRenderer>[0]> = {}) {
  return render(
    <SvgMapRenderer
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

test('a theme is a shaded area with its name and its label', () => {
  const { container } = renderMap()
  const shape = container.querySelector('path.territory')
  expect(shape).toHaveAttribute('data-theme', 't1')
  expect(shape).toHaveClass('status-hypothesis')
  expect(shape?.getAttribute('d')).toMatch(/^M/)
  expect((shape as SVGPathElement).style.color).not.toBe('')
  const name = container.querySelector('.territory-name')
  expect(name).toHaveTextContent('Theme: Around reviews')
  // A grouping nobody stated says so wherever it is drawn.
  expect(within(name as HTMLElement).getByText('Hypothesis')).toBeInTheDocument()
  expect(themeColour(1)).not.toBe(themeColour(2))
  expect(themeColour(7)).toBe(themeColour(1))
})

test('a pattern is a line through its steps in order, named with its label', () => {
  const { container } = renderMap()
  const route = screen.getByRole('img', { name: 'Pattern: dread, then going quiet, then relief (hypothesis)' })
  expect(route).toHaveAttribute('data-route', 'p1')
  expect(route.getAttribute('d')).toMatch(/^M300,300/)
  // One arrowhead for each leg, turned the way the leg runs.
  expect(container.querySelectorAll('.route-arrow')).toHaveLength(2)
  expect(routeArrows([[0, 0], [10, 0], [10, 10]])).toEqual([
    { at: [5, 0], degrees: 0 },
    { at: [10, 5], degrees: 90 },
  ])
})

test('a route with a hidden step is not drawn, and a theme goes when all its members do', () => {
  const { container, rerender } = renderMap({ hiddenIds: new Set(['relief']) })
  expect(container.querySelector('path.route')).toBeNull()
  expect(container.querySelector('path.territory')).not.toBeNull()
  rerender(
    <SvgMapRenderer
      document={MAP}
      hiddenIds={new Set(['dread', 'going quiet', 'relief'])}
      selectedNodeId={null}
      selectedEdgeId={null}
      lines={[]}
      onSelectNode={vi.fn()}
      onSelectEdge={vi.fn()}
    />,
  )
  expect(container.querySelector('path.territory')).toBeNull()
  expect(container.querySelector('.territory-name')).toBeNull()
})

test('a map without themes or patterns draws neither', () => {
  const { container } = renderMap({ document: { ...MAP, territories: [], routes: [] } })
  expect(container.querySelector('path.territory, path.route')).toBeNull()
})

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return { ...actual, api: { GET: vi.fn(), POST: vi.fn() } }
})

test('themes and patterns can be switched off from the toolbar', async () => {
  const { api } = await import('../api/client')
  vi.mocked(api.GET).mockImplementation(((path: string) =>
    Promise.resolve({ data: path === '/api/v1/map' ? MAP : [], response: new Response() })) as never)
  const { container } = render(
    <MemoryRouter>
      <MapPage />
    </MemoryRouter>,
  )
  const group = await screen.findByRole('group', { name: 'Inferred themes and patterns' })
  const themes = within(group).getByRole('button', { name: 'Themes · 1' })
  const patterns = within(group).getByRole('button', { name: 'Patterns · 1' })
  expect(themes).toHaveAttribute('aria-pressed', 'true')
  expect(container.querySelector('path.territory')).not.toBeNull()
  fireEvent.click(themes)
  await waitFor(() => expect(container.querySelector('path.territory')).toBeNull())
  expect(container.querySelector('path.route')).not.toBeNull()
  fireEvent.click(patterns)
  await waitFor(() => expect(container.querySelector('path.route')).toBeNull())
})
