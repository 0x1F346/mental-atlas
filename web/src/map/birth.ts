// The order the runes come in when the atlas first opens (D-124): the owner's own star,
// then the part of the life it stands in, then every other part, the one with the most
// first. In each part the constellations come by size, and after them what belongs to
// none, from the middle outwards.
import type { LifeArea } from '../api/generated/vocabulary'
import type { SkyMap, SkyRune } from './layout'

/** How much of a part's turn runs on into the next one's. */
const LAP = 0.5
/** After the owner's own star, a breath before anything else. */
const LEAD = 0.14
/** The share of a part's turn its constellations take, when it also has runes that belong to none. */
const GATHERED = 0.6
/** The stars of one constellation come almost together, from its middle: over this long at most. */
const BLOOM_MS = 140

const far = (rune: SkyRune, from: { x: number; y: number }) => Math.hypot(rune.x - from.x, rune.y - from.y)

/** For every rune, how long after the first one it comes, in milliseconds. None is later than `span`. */
export function birthTimes(sky: SkyMap, span: number): Map<string, number> {
  const times = new Map<string, number>()
  const byArea = new Map<LifeArea, SkyRune[]>()
  for (const rune of sky.runes.values()) byArea.set(rune.area, [...(byArea.get(rune.area) ?? []), rune])
  const count = (area: LifeArea) => byArea.get(area)?.length ?? 0
  const home = [...sky.runes.values()].find((rune) => rune.mark.is_self)?.area ?? 'self'
  const order = sky.areas
    .filter((area) => count(area.key) > 0)
    .sort((a, b) => Number(b.key === home) - Number(a.key === home) || count(b.key) - count(a.key))
  // Every part has a turn. The turns begin evenly, and each runs on a little into the next.
  const slot = span / (order.length + LAP)
  const turn = slot * (1 + LAP)

  order.forEach((area, index) => {
    const start = index * slot
    const runes = byArea.get(area.key) ?? []
    const own = runes.find((rune) => rune.mark.is_self)
    if (own) times.set(own.id, start)
    const lead = own ? turn * LEAD : 0
    const room = turn - lead

    const groups = new Map<string, SkyRune[]>()
    const loose: SkyRune[] = []
    for (const rune of runes) {
      if (rune === own) continue
      if (rune.constellation === null) loose.push(rune)
      else groups.set(rune.constellation, [...(groups.get(rune.constellation) ?? []), rune])
    }
    // The biggest first. Constellations of one size come together.
    const sizes = [...new Set([...groups.values()].map((members) => members.length))].sort((a, b) => b - a)
    const gathered = sizes.length === 0 ? 0 : loose.length === 0 ? 1 : GATHERED
    const step = sizes.length === 0 ? 0 : (room * gathered) / sizes.length
    for (const [id, members] of groups) {
      const at = start + lead + sizes.indexOf(members.length) * step
      const one = sky.constellations.find((item) => item.id === id)
      const middle = one ?? {
        x: members.reduce((sum, rune) => sum + rune.x, 0) / members.length,
        y: members.reduce((sum, rune) => sum + rune.y, 0) / members.length,
      }
      const reach = Math.max(1, ...members.map((rune) => far(rune, middle)))
      const bloom = Math.min(step * 0.8, BLOOM_MS)
      for (const rune of members) times.set(rune.id, at + (far(rune, middle) / reach) * bloom)
    }
    loose
      .sort((a, b) => far(a, area) - far(b, area))
      .forEach((rune, place) => times.set(rune.id, start + lead + room * (gathered + ((1 - gathered) * place) / loose.length)))
  })
  return times
}
