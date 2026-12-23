// How the atlas is gathered into constellations, so that a few hundred runes read as a
// few dozen named places. Nothing here is stored and nothing is inferred: a theme the
// analysis found is drawn as one, and what no theme holds is gathered around the rune
// most of it is connected to.
import type { LifeArea } from '../api/generated/vocabulary'
import type { Landmark, Link, MapDocument, Territory } from './types'

export interface Constellation {
  /** The theme's own id, or `around:` and the id of the rune in its middle. */
  id: string
  area: LifeArea
  name: string
  /** What it is called when themes are switched off. */
  plainName: string
  /** The runes in it, the most mentioned first. All of them live in `area`. */
  memberIds: string[]
  /** The theme it draws. Null when it is only a rune and what it is connected to. */
  theme: Territory | null
}

export interface Gathered {
  constellations: Constellation[]
  /** Runes that belong to no constellation. */
  loose: string[]
}

/** A theme is drawn from two runes up; a gathering without a name needs three. */
const LEAST_AROUND = 3
const MOST_AROUND = 14

function byWeight(a: Landmark, b: Landmark): number {
  return b.evidence_count - a.evidence_count || (a.id < b.id ? -1 : 1)
}

/** Who is connected to whom. The owner is left out: nearly everything is connected to them. */
export function neighboursOf(links: readonly Link[], ids: ReadonlySet<string>): Map<string, Set<string>> {
  const near = new Map<string, Set<string>>()
  for (const link of links) {
    if (!ids.has(link.from_id) || !ids.has(link.to_id) || link.from_id === link.to_id) continue
    for (const [one, other] of [
      [link.from_id, link.to_id],
      [link.to_id, link.from_id],
    ] as const) {
      const set = near.get(one) ?? new Set<string>()
      set.add(other)
      near.set(one, set)
    }
  }
  return near
}

const known = new WeakMap<MapDocument, Gathered>()

/** The constellations of a map. The same map always gives the same ones. */
export function gather(map: MapDocument): Gathered {
  const before = known.get(map)
  if (before) return before
  const marks = new Map(map.landmarks.filter((mark) => !mark.is_self).map((mark) => [mark.id, mark]))
  const free = new Set(marks.keys())
  const constellations: Constellation[] = []

  function take(id: string, area: LifeArea, members: Landmark[], theme: Territory | null) {
    const ranked = [...members].sort(byWeight)
    const first = ranked[0]
    if (!first) return
    const around = `Around ${first.name}`
    constellations.push({
      id,
      area,
      name: theme?.name ?? around,
      plainName: around,
      memberIds: ranked.map((mark) => mark.id),
      theme,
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
      if (made) made.name = made.plainName = name
      for (const id of inside) {
        here.delete(id)
        near.delete(id)
        for (const set of near.values()) set.delete(id)
      }
    }
  }
  const found = { constellations, loose: [...free] }
  known.set(map, found)
  return found
}

/**
 * The lines that draw a constellation: just enough of its connections to hold it
 * together, the shortest first, so it reads as a figure and not as a net. Choosing a rune
 * shows every connection it has.
 */
export function figure(
  memberIds: readonly string[],
  links: readonly Link[],
  at: (id: string) => { x: number; y: number } | undefined,
): Link[] {
  const parent = new Map(memberIds.map((id) => [id, id]))
  const root = (id: string): string => {
    let top = id
    while (parent.get(top) !== top) top = parent.get(top) ?? top
    parent.set(id, top)
    return top
  }
  const length = (link: Link) => {
    const a = at(link.from_id)
    const b = at(link.to_id)
    return a && b ? Math.hypot(a.x - b.x, a.y - b.y) : Infinity
  }
  return links
    .filter((link) => parent.has(link.from_id) && parent.has(link.to_id))
    .map((link) => ({ link, length: length(link) }))
    .sort((a, b) => a.length - b.length || (a.link.id < b.link.id ? -1 : 1))
    .flatMap(({ link }) => {
      const a = root(link.from_id)
      const b = root(link.to_id)
      if (a === b) return []
      parent.set(a, b)
      return [link]
    })
}
