// How the atlas is gathered into constellations, so that a few hundred runes read as a
// few dozen named places. The server works out which runes are in which (D-137), so the
// sky and Ljós speak of the same ones: a theme the analysis found is one, and what no
// theme holds is gathered around the rune most of it is connected to. The owner can give
// one a name and write a note on it.
import type { LifeArea } from '../api/generated/vocabulary'
import type { Link, MapDocument, Territory } from './types'

export interface Constellation {
  id: string
  area: LifeArea
  /** What it is called: by the owner, else by its theme, else by the rune in its middle. */
  name: string
  /** What it is called when themes are switched off. */
  plainName: string
  /** The owner's own name for it and note on it, when they gave one. */
  ownerName: string | null
  note: string | null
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

/** The constellations of a map, as the server gathered them. */
export function gather(map: MapDocument): Gathered {
  const before = known.get(map)
  if (before) return before
  const themes = new Map(map.territories.map((theme) => [theme.id, theme]))
  const constellations = map.constellations.map((one) => ({
    id: one.id,
    area: one.life_area,
    name: one.name,
    plainName: one.plain_name,
    ownerName: one.owner_name ?? null,
    note: one.note ?? null,
    memberIds: one.member_ids,
    theme: one.theme_id ? (themes.get(one.theme_id) ?? null) : null,
  }))
  const taken = new Set(constellations.flatMap((one) => one.memberIds))
  const loose = map.landmarks.filter((mark) => !mark.is_self && !taken.has(mark.id)).map((mark) => mark.id)
  const found = { constellations, loose }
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
