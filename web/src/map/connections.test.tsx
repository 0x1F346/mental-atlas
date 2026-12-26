import { fireEvent, render, screen, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'

import ConnectionPanel, { byType, byWeight } from './ConnectionPanel'
import CosmosMapRenderer from './CosmosMapRenderer'
import { withConstellations } from './testMap'
import type { Connections, Landmark, MapDocument } from './types'

type Summary = Connections['first']

function summary(id: string, type: Summary['type'] = 'person'): Summary {
  return { id, type, kind: null, name: id, status: 'stated', status_line: 's', is_hypothesis: false, labels: {} }
}

const CONNECTIONS: Connections = {
  first: summary('Ana'),
  second: summary('Bea'),
  between: [summary('dread', 'feeling'), summary('going quiet', 'behaviour'), summary('shame', 'feeling')],
  edges: [
    { edge_id: 'e1', type: 'ABOUT', from_id: 'dread', to_id: 'Ana', status: 'stated', is_hypothesis: false, evidence_count: 1 },
    { edge_id: 'e2', type: 'ABOUT', from_id: 'dread', to_id: 'Bea', status: 'hypothesis', is_hypothesis: true, evidence_count: 1 },
    { edge_id: 'e3', type: 'CONFLICTS_WITH', from_id: 'Ana', to_id: 'Bea', status: 'stated', is_hypothesis: false, evidence_count: 2 },
  ],
  direct: true,
  max_hops: 3,
  truncated: false,
}

function renderPanel(connections = CONNECTIONS, hiddenTypes = new Set<string>()) {
  const handlers = { onSelectNode: vi.fn(), onOpenEdge: vi.fn(), onClose: vi.fn() }
  render(<ConnectionPanel connections={connections} hiddenTypes={hiddenTypes} {...handlers} />)
  return handlers
}

test('concepts in between are grouped by type, keeping their order', () => {
  expect(byType(CONNECTIONS.between).map(([type, nodes]) => [type, nodes.map((node) => node.name)])).toEqual([
    ['feeling', ['dread', 'shame']],
    ['behaviour', ['going quiet']],
  ])
})

test('the panel names the pair, what lies between, and each relationship used', () => {
  const handlers = renderPanel()
  expect(screen.getByRole('heading', { name: 'Ana and Bea' })).toBeInTheDocument()
  expect(screen.getByTestId('connection-summary')).toHaveTextContent('Related directly; 3 concepts in between')
  const between = screen.getByRole('region', { name: 'In between' })
  fireEvent.click(within(between).getByRole('button', { name: 'dread' }))
  expect(handlers.onSelectNode).toHaveBeenCalledWith('dread')
  const how = screen.getByRole('region', { name: 'How' })
  expect(within(how).getByText('Hypothesis')).toBeInTheDocument()
  fireEvent.click(within(how).getByRole('button', { name: 'Ana · conflicts with · Bea' }))
  expect(handlers.onOpenEdge).toHaveBeenCalledWith('Ana', 'e3')
})

test('with a lot between them the five with most behind them are shown, and the rest are one press away', () => {
  const ids = ['a', 'b', 'c', 'd', 'e', 'f', 'g']
  const edges = ids.map((id, index) => ({
    edge_id: `to-${id}`,
    type: 'ABOUT' as const,
    from_id: id,
    to_id: 'Ana',
    status: 'stated' as const,
    is_hypothesis: false,
    // The later ones have more behind them.
    evidence_count: index + 1,
  }))
  const crowded = { ...CONNECTIONS, between: ids.map((id) => summary(id, 'feeling')), edges }
  expect(byWeight(crowded).map((node) => node.id)).toEqual([...ids].reverse())
  renderPanel(crowded)
  for (const name of ['In between', 'How']) {
    const section = screen.getByRole('region', { name })
    const more = within(section).getByText('and 2 more').closest('details') as HTMLElement
    expect(within(section).getAllByRole('button')).toHaveLength(7)
    expect(within(more).getAllByRole('button').map((button) => button.textContent?.[0])).toEqual(
      name === 'How' ? ['a', 'b'] : ['b', 'a'],
    )
  }
})

test('connection kinds that are switched off are left out of How, and counted', () => {
  renderPanel(CONNECTIONS, new Set(['CONFLICTS_WITH']))
  const how = screen.getByRole('region', { name: 'How' })
  expect(within(how).queryByRole('button', { name: /conflicts with/ })).not.toBeInTheDocument()
  expect(within(how).getByText('1 more is switched off under Connections.')).toBeInTheDocument()
})

test('two concepts with nothing between them say so', () => {
  renderPanel({ ...CONNECTIONS, between: [], edges: [], direct: false })
  expect(screen.getByTestId('connection-summary')).toHaveTextContent('Nothing in the atlas connects them within 3 steps.')
})

function mark(id: string, x: number): Landmark {
  return {
    id,
    type: 'feeling',
    kind: null,
    name: id,
    x,
    y: 300,
    life_area: 'work',
    status: 'stated',
    status_line: 's',
    is_hypothesis: false,
    labels: {},
    echoes: [],
    chapters: [],
    placed_by: 'none',
    noticed_by: ['self'],
    evidence_count: 1,
    first_seen_at: null,
    last_seen_at: null,
    is_self: false,
    source_ids: [],
  }
}

const MAP: MapDocument = withConstellations({
  chapters: { birth_year: null, adolescence_from: 13, adulthood_from: 18 },
  links: [],
  layout_version: 1,
  unsorted_count: 0,
  territories: [],
  routes: [],
  markers: [],
  size: 1000,
  regions: [{ key: 'work', name: 'Work', anchor: [300, 300], polygon: [[100, 100], [600, 100], [600, 600], [100, 600]], light: 0.5 }],
  landmarks: [mark('Ana', 200), mark('dread', 300), mark('Bea', 400), mark('elsewhere', 500)],
})

test('a shift-click picks a second landmark; a plain click does not', () => {
  const onSelectNode = vi.fn()
  render(
    <CosmosMapRenderer
      document={MAP}
      hiddenIds={new Set()}
      selectedNodeId="Ana"
      selectedEdgeId={null}
      lines={[]}
      onSelectNode={onSelectNode}
      onSelectEdge={vi.fn()}
    />,
  )
  fireEvent.click(screen.getByRole('button', { name: /Bea/ }), { shiftKey: true })
  fireEvent.click(screen.getByRole('button', { name: /dread/ }))
  expect(onSelectNode.mock.calls).toEqual([['Bea', true], ['dread']])
})

test('with a pair chosen, both ends are selected, the way between is drawn and the rest dims', () => {
  render(
    <CosmosMapRenderer
      document={MAP}
      hiddenIds={new Set()}
      selectedNodeId="Ana"
      compareNodeId="Bea"
      highlightIds={new Set(['Ana', 'Bea', 'dread'])}
      selectedEdgeId={null}
      lines={[
        { edgeId: 'e1', type: 'ABOUT', fromId: 'dread', otherId: 'Ana', isHypothesis: false },
        { edgeId: 'e2', type: 'ABOUT', fromId: 'dread', otherId: 'Bea', isHypothesis: false },
      ]}
      onSelectNode={vi.fn()}
      onSelectEdge={vi.fn()}
    />,
  )
  const landmark = (name: string) => {
    const found = screen.getAllByRole('button', { name: new RegExp(name) }).find((item) => item.classList.contains('lm'))
    if (!found) throw new Error(`no landmark ${name}`)
    return found
  }
  expect(landmark('Ana')).toHaveAttribute('aria-pressed', 'true')
  expect(landmark('Bea')).toHaveAttribute('aria-pressed', 'true')
  expect(landmark('elsewhere')).toHaveClass('dimmed')
  expect(landmark('dread')).not.toHaveClass('dimmed')
  expect(screen.getByRole('button', { name: 'Relationship: dread about Bea' })).toBeInTheDocument()
})
