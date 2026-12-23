import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'

import { nearestDistances, tightestSpacing } from './appearance'
import SvgMapRenderer, { maxZoomFor, ROOM_PX } from './SvgMapRenderer'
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

function mapOf(landmarks: Landmark[]): MapDocument {
  return {
    layout_version: 2,
    unsorted_count: 0,
    chapters: { birth_year: null, adolescence_from: 13, adulthood_from: 18 },
    links: [],
    size: 1000,
    regions: [{ key: 'work', name: 'Work', anchor: [300, 300], polygon: [[100, 100], [900, 100], [900, 900], [100, 900]], light: 0.5 }],
    landmarks,
    territories: [],
    routes: [],
    markers: [],
  }
}

function show(document: MapDocument, props: Partial<Parameters<typeof SvgMapRenderer>[0]> = {}) {
  return render(
    <SvgMapRenderer
      document={document}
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

// In tests the frame is 1000 by 800, so one map unit is 0.608 pixels at 100%.
const SCALE = 0.608

test('each landmark knows how far its nearest neighbour is', () => {
  const nearest = nearestDistances([landmark('a', 0, 0), landmark('b', 3, 4), landmark('c', 103, 4)])
  expect([nearest.get('a'), nearest.get('b'), nearest.get('c')]).toEqual([5, 5, 100])
  expect(nearestDistances([landmark('alone', 5, 5)]).get('alone')).toBe(Infinity)
})

test('the spacing of the most crowded part ignores stacked landmarks and the odd close pair', () => {
  const spread = new Map(Array.from({ length: 40 }, (_, index) => [`n${index}`, 36]))
  expect(tightestSpacing(spread)).toBe(36)
  expect(tightestSpacing(new Map([...spread, ['pair', 8]]))).toBe(36)
  expect(tightestSpacing(new Map([...spread, ['a', 8], ['b', 8], ['c', 8], ['d', 0]]))).toBe(8)
  expect(tightestSpacing(new Map())).toBe(Infinity)
})

test('a map with room stops at 600 percent; a crowded one zooms deep enough to draw landmarks apart', () => {
  expect(maxZoomFor(36, SCALE)).toBe(6)
  expect(maxZoomFor(Infinity, SCALE)).toBe(6)
  expect(maxZoomFor(14, SCALE)).toBe(6)
  const deep = maxZoomFor(6, SCALE)
  expect(deep).toBeGreaterThan(6)
  // At the deepest zoom the tightest landmarks have room to be drawn in full.
  expect(6 * SCALE * deep).toBeGreaterThanOrEqual(ROOM_PX)
  expect(maxZoomFor(0.5, SCALE)).toBe(24)
})

test('landmarks packed closer than their size stay dots, even the prominent ones, until one is chosen', () => {
  // Five hundred landmarks eight units apart: about five pixels at 100%.
  const packed = Array.from({ length: 500 }, (_, index) =>
    landmark(`p${index}`, 200 + (index % 25) * 8, 200 + Math.floor(index / 25) * 8, { evidence_count: 1 + (index % 7) }),
  )
  const { container } = show(mapOf([...packed, landmark('far', 800, 800)]), { selectedNodeId: 'p3' })
  expect(container.querySelectorAll('.lm')).toHaveLength(501)
  // Only the chosen one and the one with room are drawn in full.
  expect(container.querySelectorAll('.lm:not(.compact)')).toHaveLength(1)
  expect(screen.getByRole('button', { name: /^Feeling: p3 / })).not.toHaveClass('compact')
  // A dot still carries its name for a reader and keeps its label when it is prominent.
  expect(screen.getByRole('button', { name: /^Feeling: p6 / })).toHaveClass('compact')
  expect(container.querySelectorAll('.lm.compact .lm-label').length).toBeGreaterThan(0)
})

test('a map with room is drawn as before', () => {
  const roomy = Array.from({ length: 10 }, (_, index) => landmark(`r${index}`, 200 + index * 40, 300))
  const { container } = show(mapOf(roomy))
  expect(container.querySelectorAll('.lm.compact')).toHaveLength(0)
})
