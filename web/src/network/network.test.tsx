import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import { layout, SIZE } from './layout'
import NetworkPage from './NetworkPage'
import type { Network, NetworkNode } from './types'

afterEach(async () => {
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
})

function node(id: string, name: string, more: Partial<NetworkNode> = {}): NetworkNode {
  return {
    id,
    type: 'feeling',
    kind: null,
    name,
    status: 'stated',
    status_line: 'You said this',
    is_hypothesis: false,
    labels: {},
    life_area: 'work',
    evidence_count: 2,
    ...more,
  }
}

const NETWORK: Network = {
  nodes: [
    node('n1', 'dread', { evidence_count: 5 }),
    node('n2', 'going quiet', { type: 'behaviour' }),
    node('n3', 'a possible fear', { type: 'belief', status: 'hypothesis', status_line: 'A guess', is_hypothesis: true }),
    node('n4', 'Dana', { type: 'person' }),
  ],
  edges: [
    { edge_id: 'e1', type: 'LED_TO', from_id: 'n1', to_id: 'n2', status: 'stated', status_line: 'You said this', is_hypothesis: false },
    { edge_id: 'e2', type: 'CAME_FROM', from_id: 'n1', to_id: 'n3', status: 'hypothesis', status_line: 'A guess', is_hypothesis: true },
  ],
  total: 4,
}

function show(network: Network) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(network), { status: 200, headers: { 'content-type': 'application/json' } })),
  )
  return render(
    <MemoryRouter>
      <NetworkPage />
    </MemoryRouter>,
  )
}

test('the layout is the same every time, keeps everything in view and pulls related concepts together', () => {
  const ids = Array.from({ length: 40 }, (_, index) => `id-${index}`)
  const links = [{ from: 'id-0', to: 'id-1' }]
  const first = layout(ids, links)
  const second = layout(ids, links)

  expect([...first]).toEqual([...second])
  for (const at of first.values()) {
    expect(Number.isFinite(at.x) && Number.isFinite(at.y)).toBe(true)
    expect(at.x >= 0 && at.x <= SIZE && at.y >= 0 && at.y <= SIZE).toBe(true)
  }
  const far = (a: string, b: string, placed = first) => {
    const [p, q] = [placed.get(a), placed.get(b)]
    return p && q ? Math.hypot(p.x - q.x, p.y - q.y) : NaN
  }
  expect(far('id-0', 'id-1')).toBeLessThan(far('id-0', 'id-1', layout(ids, [])))
  // No two concepts end on the same spot.
  const spots = new Set([...first.values()].map((at) => `${Math.round(at.x)}:${Math.round(at.y)}`))
  expect(spots.size).toBe(ids.length)
  expect(layout([], []).size).toBe(0)
  expect(layout(['only'], [{ from: 'only', to: 'gone' }]).size).toBe(1)
})

test('every concept is drawn and named for a screen reader, with a hypothesis said to be one', async () => {
  show(NETWORK)

  const drawing = await screen.findByRole('group', { name: 'Network of concepts' })
  expect(within(drawing).getAllByRole('button')).toHaveLength(4)
  expect(within(drawing).getByRole('button', { name: 'Feeling: dread (stated)' })).toBeTruthy()
  expect(within(drawing).getByRole('button', { name: 'Belief: a possible fear (hypothesis)' })).toBeTruthy()
  expect(drawing.querySelectorAll('line.network-edge')).toHaveLength(2)
  expect(drawing.querySelectorAll('line.network-edge.hypothesis')).toHaveLength(1)
  expect(screen.getByTestId('network-count').textContent).toBe('4 concepts, 2 relationships.')
  expect(screen.getByText(/A dashed line or outline is a hypothesis/)).toBeTruthy()
})

test('choosing a concept shows what it is related to, a guess labelled, and the way to its evidence', async () => {
  show(NETWORK)
  const drawing = await screen.findByRole('group', { name: 'Network of concepts' })

  fireEvent.click(within(drawing).getByRole('button', { name: 'Feeling: dread (stated)' }))

  const chosen = screen.getByRole('region', { name: 'Chosen concept' })
  expect(within(chosen).getByRole('heading', { name: 'dread' })).toBeTruthy()
  const related = within(chosen).getByRole('list', { name: 'Related' })
  expect(within(related).getAllByRole('listitem')).toHaveLength(2)
  expect(within(related).getByText('Hypothesis')).toBeTruthy()
  expect(within(chosen).getByRole('link', { name: /Open in the atlas/ }).getAttribute('href')).toBe('/atlas?node=n1')
  // The unrelated concept is dimmed, not removed.
  expect(drawing.querySelectorAll('.network-node.dimmed')).toHaveLength(1)

  fireEvent.click(within(related).getByRole('button', { name: 'going quiet' }))
  expect(within(screen.getByRole('region', { name: 'Chosen concept' })).getByRole('heading', { name: 'going quiet' })).toBeTruthy()
  expect(screen.getByText('dread led to this')).toBeTruthy()
})

test('a drawing that was cut says so, and an empty atlas says there is nothing yet', async () => {
  show({ ...NETWORK, total: 900 })
  expect((await screen.findByTestId('network-count')).textContent).toBe(
    'Showing the 4 concepts with the most behind them, of 900.',
  )
  cleanup()
  show({ nodes: [], edges: [], total: 0 })
  expect(await screen.findByText('There is nothing to draw yet.')).toBeTruthy()
})
