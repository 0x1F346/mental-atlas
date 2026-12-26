import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import CosmosMapRenderer from './CosmosMapRenderer'
import ItemControls from './ItemControls'
import { withConstellations } from './testMap'
import type { Evidence, Landmark, MapDocument, NodeDetail } from './types'

afterEach(() => vi.unstubAllGlobals())

function mark(id: string, more: Partial<Landmark> = {}): Landmark {
  return {
    id,
    type: 'person',
    kind: null,
    name: id,
    x: 300,
    y: 700,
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
    ...more,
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
  regions: [
    { key: 'work', name: 'Work', anchor: [300, 700], polygon: [[200, 600], [400, 600], [400, 800], [200, 800]], light: 0.5 },
    { key: 'family', name: 'Family', anchor: [700, 300], polygon: [[600, 200], [800, 200], [800, 400], [600, 400]], light: 0.5 },
  ],
  landmarks: [mark('Dana', { echoes: [{ area: 'family', x: 700, y: 300 }] }), mark('Bea', { x: 350, y: 650 })],
})

test('a concept in a second area is drawn there as a twin that selects the same concept', () => {
  const onSelectNode = vi.fn()
  const { container, rerender } = render(
    <CosmosMapRenderer
      document={MAP}
      hiddenIds={new Set()}
      selectedNodeId={null}
      selectedEdgeId={null}
      lines={[]}
      onSelectNode={onSelectNode}
      onSelectEdge={vi.fn()}
    />,
  )
  const twin = screen.getByRole('button', { name: /Dana.*also in Family/ })
  expect(twin).toHaveAttribute('data-echo-of', 'Dana')
  expect(container.querySelectorAll('.echo')).toHaveLength(1)
  fireEvent.click(twin)
  expect(onSelectNode).toHaveBeenCalledWith('Dana')

  // Hidden by a filter, the concept takes its twin with it.
  rerender(
    <CosmosMapRenderer
      document={MAP}
      hiddenIds={new Set(['Dana'])}
      selectedNodeId={null}
      selectedEdgeId={null}
      lines={[]}
      onSelectNode={onSelectNode}
      onSelectEdge={vi.fn()}
    />,
  )
  expect(screen.queryByRole('button', { name: /also in Family/ })).toBeNull()
  expect(container.querySelectorAll('.echo')).toHaveLength(0)
})

test('the owner chooses the other areas in the edit form; the home area is not offered', async () => {
  const sent: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request) => {
      if (input.method === 'PATCH') sent.push(await input.json())
      return new Response(JSON.stringify({ id: 'job', status: 'succeeded', error: null }), {
        status: input.method === 'PATCH' ? 202 : 200,
        headers: { 'content-type': 'application/json' },
      })
    }),
  )
  const node: NodeDetail = {
    id: 'dana',
    type: 'person',
    kind: null,
    name: 'Dana',
    description: null,
    attributes: {},
    labels: {},
    aliases: [],
    life_area: 'work',
    also_in: ['family'],
    chapters: [],
    placed_by: 'none',
    status: 'stated',
    status_line: 's',
    is_hypothesis: false,
    noticed_by: ['self'],
    evidence_count: 1,
    first_seen_at: null,
    last_seen_at: null,
    is_self: false,
    relationships: [],
  }
  const evidence: Evidence = {
    target_kind: 'node',
    target_id: 'dana',
    title: 'Dana',
    status: 'stated',
    status_line: 's',
    is_hypothesis: false,
    items: [],
  }
  const onApplied = vi.fn()
  render(<ItemControls node={node} evidence={evidence} landmarks={[]} onApplied={onApplied} />)
  fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const group = screen.getByRole('group', { name: 'Also appears in' })
  expect(group).not.toHaveTextContent('Work')
  expect(screen.getByRole('checkbox', { name: 'Family' })).toBeChecked()
  fireEvent.click(screen.getByRole('checkbox', { name: 'Friendships' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(onApplied).toHaveBeenCalled())
  expect(sent).toEqual([{ changes: { also_in: ['family', 'friendships'] }, confirm: false, reason: null }])
})
