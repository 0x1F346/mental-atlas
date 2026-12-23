import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import EvidencePanel from './EvidencePanel'
import ItemControls from './ItemControls'
import { attributesToSave, parseNames } from './labels'
import { hiddenLandmarks } from './filters'
import type { Evidence, Landmark, NodeDetail } from './types'

afterEach(() => vi.unstubAllGlobals())

const DANA: NodeDetail = {
  id: 'dana',
  type: 'person',
  kind: null,
  name: 'Dana',
  description: null,
  attributes: { relationship_to_owner: 'manager', time_status: 'current' },
  labels: { time_status: 'current' },
  aliases: ['my manager'],
  life_area: 'work',
  also_in: [],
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

const EVIDENCE: Evidence = {
  target_kind: 'node',
  target_id: 'dana',
  title: 'Dana',
  status: 'stated',
  status_line: 's',
  is_hypothesis: false,
  items: [],
}

function mark(id: string, more: Partial<Landmark> = {}): Landmark {
  return {
    id,
    type: 'person',
    kind: null,
    name: id,
    x: 1,
    y: 1,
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

/** Answers the edit with a finished job and keeps what was sent. */
function stubEdits() {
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
  return sent
}

test('saving a label sends every field, so the ones not shown are kept', () => {
  const before = { relationship_to_owner: 'manager', time_status: 'current', is_self: false }
  expect(attributesToSave(before, { time_status: 'current' }, 'person', false)).toBeNull()
  expect(attributesToSave(before, { time_status: 'past', vital_status: 'living' }, 'person', false)).toEqual({
    relationship_to_owner: 'manager',
    time_status: 'past',
    vital_status: 'living',
  })
  // Clearing a label removes it.
  expect(attributesToSave(before, { time_status: '' }, 'person', false)).toEqual({ relationship_to_owner: 'manager' })
  // A new type keeps only the labels that type has.
  expect(attributesToSave(before, { time_status: 'past', vital_status: 'living' }, 'role', true)).toEqual({
    time_status: 'past',
  })
  expect(attributesToSave(before, {}, 'feeling', true)).toBeNull()
  expect(parseNames(' Dana R, my boss,, Dana R ')).toEqual(['Dana R', 'my boss'])
})

test('the owner sets labels and other names in the edit form', async () => {
  const sent = stubEdits()
  const onApplied = vi.fn()
  render(<ItemControls node={DANA} evidence={EVIDENCE} landmarks={[]} onApplied={onApplied} />)
  fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText('In your life')).toHaveValue('current')
  expect(screen.getByLabelText('Living or deceased')).toHaveValue('')
  expect(screen.queryByLabelText('Part of life')).not.toBeInTheDocument()

  fireEvent.change(screen.getByLabelText('In your life'), { target: { value: 'past' } })
  fireEvent.change(screen.getByLabelText('Living or deceased'), { target: { value: 'living' } })
  fireEvent.change(screen.getByLabelText('Other names'), { target: { value: 'my manager, Dana R' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(onApplied).toHaveBeenCalledWith(false))
  expect(sent).toEqual([
    {
      changes: {
        attributes: { relationship_to_owner: 'manager', time_status: 'past', vital_status: 'living' },
        aliases: ['my manager', 'Dana R'],
      },
      confirm: false,
      reason: null,
    },
  ])
})

test('a goal offers its part of life, and labels show as chips in the panel', () => {
  const goal: NodeDetail = {
    ...DANA,
    id: 'goal',
    type: 'goal',
    name: 'run a marathon',
    attributes: { category: 'health' },
    labels: { category: 'health' },
    aliases: [],
  }
  render(
    <EvidencePanel
      node={goal}
      evidence={{ ...EVIDENCE, target_id: 'goal', title: 'run a marathon' }}
      landmarks={[]}
      hiddenTypes={new Set()}
      onClose={vi.fn()}
      onSelectNode={vi.fn()}
      onSelectEdge={vi.fn()}
      onApplied={vi.fn()}
      onCompare={vi.fn()}
    />,
  )
  expect(screen.getByRole('list', { name: 'Labels' })).toHaveTextContent('Health')
  fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText('Part of life')).toHaveValue('health')
  expect(screen.queryByLabelText('In your life')).not.toBeInTheDocument()
})

test('the time and goal filters narrow the map to what carries that label', () => {
  const marks = [
    mark('ex', { labels: { time_status: 'past' } }),
    mark('friend', { labels: { time_status: 'current' } }),
    mark('unlabelled'),
    mark('marathon', { type: 'goal', labels: { category: 'health' } }),
    mark('me', { is_self: true }),
  ]
  const none = {
    types: new Set<never>(),
    noticed: new Set<never>(),
    sourceId: '',
    times: new Set<string>(),
    categories: new Set<string>(),
  }
  expect(hiddenLandmarks(marks, none)).toEqual(new Set())
  expect(hiddenLandmarks(marks, { ...none, times: new Set(['past']) })).toEqual(
    new Set(['friend', 'unlabelled', 'marathon']),
  )
  expect(hiddenLandmarks(marks, { ...none, categories: new Set(['health']) })).toEqual(
    new Set(['ex', 'friend', 'unlabelled']),
  )
})
