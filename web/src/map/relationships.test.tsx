import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, test, vi } from 'vitest'

import { RELATIONSHIP_TYPES } from '../api/generated/vocabulary'
import EvidencePanel from './EvidencePanel'
import { CONNECTION_GROUPS, groupRelated, RELATIONSHIP_PHRASES, typesIn } from './relationships'
import type { Evidence, NodeDetail, Relationship } from './types'

function relationship(edge_id: string, type: Relationship['type'], name: string): Relationship {
  return {
    edge_id,
    type,
    direction: 'out',
    status: 'stated',
    status_line: 's',
    is_hypothesis: false,
    evidence_count: 1,
    valid_from: null,
    valid_to: null,
    chapters: [],
    crosses: false,
    other_chapters: [],
    other: { id: name, type: 'feeling', kind: null, name, status: 'stated', status_line: 's', is_hypothesis: false, labels: {} },
  }
}

const NODE = {
  id: 'going quiet',
  type: 'behaviour',
  kind: null,
  name: 'going quiet',
  description: null,
  attributes: {},
  aliases: [],
  life_area: 'work',
  status: 'stated',
  status_line: 's',
  is_hypothesis: false,
  noticed_by: ['self'],
  evidence_count: 1,
  first_seen_at: null,
  last_seen_at: null,
  is_self: false,
  relationships: [
    relationship('e1', 'SERVES', 'safety'),
    relationship('e2', 'CONFLICTS_WITH', 'being close'),
    relationship('e3', 'LED_TO', 'relief'),
  ],
} as unknown as NodeDetail

const EVIDENCE = {
  target_kind: 'node',
  target_id: 'going quiet',
  title: 'going quiet',
  status: 'stated',
  status_line: 's',
  is_hypothesis: false,
  items: [],
} as unknown as Evidence

test('every relationship type has a phrase and belongs to exactly one connection kind', () => {
  for (const type of RELATIONSHIP_TYPES) {
    expect(RELATIONSHIP_PHRASES[type]).toHaveLength(2)
    expect(CONNECTION_GROUPS.filter((group) => (group.types as readonly string[]).includes(type))).toHaveLength(1)
  }
})

test('switching kinds off names every type they cover', () => {
  expect([...typesIn(new Set(['conflicts']))].sort()).toEqual(['BETWEEN', 'CONFLICTS_WITH'])
  expect(typesIn(new Set()).size).toBe(0)
})

test('related items are grouped by how they read from this side', () => {
  const inward = { ...relationship('e9', 'SERVES', 'avoiding'), direction: 'in' } as Relationship
  expect(groupRelated([relationship('e1', 'SERVES', 'safety'), inward], { type: 'behaviour', is_self: false }).map(([heading]) => heading)).toEqual([
    'The need underneath',
    'What tries to meet this need',
  ])
})

test('the panel leaves out connection kinds that are switched off, and says how many', () => {
  const handlers = { onSelectNode: vi.fn(), onClose: vi.fn(), onApplied: vi.fn() }
  render(
    <MemoryRouter>
      <EvidencePanel
        node={NODE}
        evidence={EVIDENCE}
        landmarks={[]}
        hiddenTypes={typesIn(new Set(['conflicts', 'causes']))}
        {...handlers}
      />
    </MemoryRouter>,
  )
  const related = screen.getByRole('region', { name: 'Related Runes' })
  expect(within(related).getByText('safety')).toBeInTheDocument()
  expect(within(related).queryByText('being close')).not.toBeInTheDocument()
  expect(within(related).queryByText('relief')).not.toBeInTheDocument()
  expect(screen.getByTestId('related-hidden')).toHaveTextContent('2 more are switched off under Connections.')
})
