// Invented maps for tests.
import { LIFE_AREA_LABELS, LIFE_AREAS } from '../api/generated/vocabulary'
import type { LifeArea } from '../api/generated/vocabulary'
import { neighboursOf } from './constellations'
import type { Landmark, Link, MapDocument, MapRendererProps, Territory } from './types'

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
  const map = {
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
  return { ...map, constellations: more.constellations ?? gathered(map) }
}

/** An invented map written out in full, with its constellations gathered as the server would. */
export function withConstellations(map: Omit<MapDocument, 'constellations'>): MapDocument {
  return { ...map, constellations: gathered(map) }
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

/** A theme is drawn from two runes up; a gathering without a name needs three. */
const LEAST_AROUND = 3
const MOST_AROUND = 14

function byWeight(a: Landmark, b: Landmark): number {
  return b.evidence_count - a.evidence_count || (a.id < b.id ? -1 : 1)
}

/**
 * The constellations of an invented map, gathered as the server gathers them
 * (`backend/atlas/constellations/gather.py`), so a test map need not list its own.
 */
export function gathered(map: Omit<MapDocument, 'constellations'>): MapDocument['constellations'] {
  const marks = new Map(map.landmarks.filter((mark) => !mark.is_self).map((mark) => [mark.id, mark]))
  const free = new Set(marks.keys())
  const constellations: (MapDocument['constellations'][number] & { theme_id: string | null })[] = []

  function take(id: string, area: LifeArea, members: Landmark[], theme: Territory | null) {
    const ranked = [...members].sort(byWeight)
    const first = ranked[0]
    if (!first) return
    const around = `Around ${first.name}`
    constellations.push({
      id,
      life_area: area,
      name: theme?.name ?? around,
      plain_name: around,
      owner_name: null,
      note: null,
      member_ids: ranked.map((mark) => mark.id),
      theme_id: theme?.id ?? null,
    })
    for (const mark of ranked) free.delete(mark.id)
  }

  for (const theme of map.territories) {
    // A rune lives in one life area. A theme that reaches into another keeps its runes
    // there too, and its card lists them all.
    const members = theme.member_ids.flatMap((id) => {
      const mark = marks.get(id)
      return mark && free.has(id) && mark.life_area === theme.life_area ? [mark] : []
    })
    if (members.length >= 2) take(theme.id, theme.life_area, members, theme)
  }

  for (const region of map.regions) {
    const here = new Set([...free].filter((id) => marks.get(id)?.life_area === region.key))
    const near = neighboursOf(map.links, here)
    for (;;) {
      let hub: Landmark | null = null
      let most = 0
      for (const id of here) {
        const mark = marks.get(id)
        const count = near.get(id)?.size ?? 0
        if (!mark || count < most) continue
        if (count > most || !hub || byWeight(mark, hub) < 0) {
          hub = mark
          most = count
        }
      }
      if (!hub || most + 1 < LEAST_AROUND) break
      const around = [...(near.get(hub.id) ?? [])]
        .flatMap((id) => marks.get(id) ?? [])
        .sort(byWeight)
        .slice(0, MOST_AROUND - 1)
      const members = [hub, ...around]
      // What hangs from one of these and from nothing else comes along, while there is room.
      const inside = new Set(members.map((mark) => mark.id))
      for (const mark of [...members]) {
        for (const id of near.get(mark.id) ?? []) {
          const other = marks.get(id)
          if (!other || inside.has(id) || members.length >= MOST_AROUND) continue
          if ([...(near.get(id) ?? [])].every((next) => inside.has(next))) {
            members.push(other)
            inside.add(id)
          }
        }
      }
      const name = `Around ${hub.name}`
      take(`around:${hub.id}`, region.key, members, null)
      const made = constellations.at(-1)
      if (made) made.name = made.plain_name = name
      for (const id of inside) {
        here.delete(id)
        near.delete(id)
        for (const set of near.values()) set.delete(id)
      }
    }
  }
  return constellations
}

