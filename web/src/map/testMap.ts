// Invented maps for tests.
import { LIFE_AREA_LABELS, LIFE_AREAS } from '../api/generated/vocabulary'
import type { Landmark, Link, MapDocument, MapRendererProps } from './types'

export function mark(id: string, more: Partial<Landmark> = {}): Landmark {
  return {
    id,
    type: 'feeling',
    kind: null,
    name: id,
    x: 500,
    y: 500,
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

export function link(from: string, to: string, more: Partial<Link> = {}): Link {
  return {
    id: `${from}>${to}`,
    type: 'LED_TO',
    from_id: from,
    to_id: to,
    is_hypothesis: false,
    evidence_count: 1,
    chapters: [],
    crosses: false,
    ...more,
  }
}

export function mapOf(landmarks: Landmark[], links: Link[] = [], more: Partial<MapDocument> = {}): MapDocument {
  return {
    layout_version: 1,
    unsorted_count: 0,
    chapters: { birth_year: null, adolescence_from: 13, adulthood_from: 18 },
    links,
    size: 1000,
    regions: LIFE_AREAS.map((key) => ({
      key,
      name: LIFE_AREA_LABELS[key],
      anchor: [500, 500],
      polygon: [
        [300, 300],
        [700, 300],
        [700, 700],
        [300, 700],
      ],
      light: 0.5,
    })),
    landmarks,
    territories: [],
    routes: [],
    markers: [],
    ...more,
  }
}

export function propsOf(document: MapDocument, more: Partial<MapRendererProps> = {}): MapRendererProps {
  return {
    document,
    hiddenIds: new Set(),
    selectedNodeId: null,
    selectedEdgeId: null,
    lines: [],
    onSelectNode: () => undefined,
    onSelectEdge: () => undefined,
    ...more,
  }
}

/** Runes joined in a ring, near one place, as many as asked for. */
export function ring(prefix: string, many: number, more: Partial<Landmark> = {}): { marks: Landmark[]; links: Link[] } {
  const marks = Array.from({ length: many }, (_, index) =>
    mark(`${prefix}${index}`, { x: 450 + (index % 8) * 12, y: 450 + Math.floor(index / 8) * 12, evidence_count: many - index, ...more }),
  )
  return { marks, links: marks.slice(1).map((one) => link(`${prefix}0`, one.id)) }
}
