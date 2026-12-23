// Where everything lies in the sky. Worked out from the saved map positions and from nothing
// that changes while it is being looked at, so a rune never moves when a filter or a
// chapter hides its neighbours, and stays near where it was when new ones arrive.
import type { LifeArea } from '../api/generated/vocabulary'
import { AREA_RADIUS, areasFor, type AreaLook } from '../cosmos/areas'
import { seeded, seedOf, TAU } from '../cosmos/maths'
import { gather, neighboursOf, type Constellation } from './constellations'
import type { Landmark, MapDocument, Region } from './types'

export interface SkyRune {
  id: string
  mark: Landmark
  area: LifeArea
  constellation: string | null
  x: number
  y: number
}

/** The same concept seen a second time, in another life area it belongs to. */
export interface SkyEcho {
  id: string
  of: Landmark
  area: LifeArea
  x: number
  y: number
}

export interface SkyConstellation extends Constellation {
  x: number
  y: number
  r: number
}

export interface SkyRegion extends AreaLook {
  name: string
  light: number
  /** How much smaller things are drawn here to make room: 1 when there is plenty. */
  fine: number
}

export interface SkyMap {
  areas: SkyRegion[]
  runes: Map<string, SkyRune>
  echoes: SkyEcho[]
  constellations: SkyConstellation[]
}

interface Spot {
  x: number
  y: number
}
interface Circle extends Spot {
  r: number
}

/** How far a constellation reaches: a handful is close together, a crowd needs room. */
export function reach(members: number): number {
  if (members <= 4) return 62
  return members <= 12 ? 84 : 84 * Math.sqrt(members / 12)
}

const ROOM = 26
/** Runes are kept this far apart, and clear of a constellation that is not theirs. */
const APART = 27

function bounds(region: Region): { x: number; y: number; r: number } {
  const xs = region.polygon.map((point) => point[0] ?? 0)
  const ys = region.polygon.map((point) => point[1] ?? 0)
  const left = Math.min(...xs)
  const right = Math.max(...xs)
  const top = Math.min(...ys)
  const bottom = Math.max(...ys)
  return { x: (left + right) / 2, y: (top + bottom) / 2, r: Math.max(right - left, bottom - top) / 2 || 1 }
}

/** Push circles apart until none overlap, each staying as near as it can to where it began. */
function settle(circles: Circle[], gap: number, fixed: Circle[] = [], rounds = 160): void {
  const home = circles.map(({ x, y }) => ({ x, y }))
  for (let round = 0; round < rounds; round++) {
    // The pull home fades, so the last rounds only make room.
    const pull = 0.04 * (1 - round / rounds)
    circles.forEach((circle, i) => {
      const start = home[i]
      if (!start) return
      circle.x += (start.x - circle.x) * pull
      circle.y += (start.y - circle.y) * pull
    })
    for (let i = 0; i < circles.length; i++) {
      const a = circles[i] as Circle
      for (let j = i + 1; j < circles.length; j++) {
        const b = circles[j] as Circle
        let dx = b.x - a.x
        let dy = b.y - a.y
        if (dx === 0 && dy === 0) {
          // Two in the very same place part along a direction of their own.
          dx = Math.cos(i * 2.4 + j)
          dy = Math.sin(i * 2.4 + j)
        }
        const distance = Math.hypot(dx, dy)
        const need = a.r + b.r + gap
        if (distance >= need) continue
        const push = ((need - distance) / distance) * 0.5
        a.x -= dx * push
        a.y -= dy * push
        b.x += dx * push
        b.y += dy * push
      }
      for (const wall of fixed) {
        const dx = a.x - wall.x || 0.01 * (i + 1)
        const dy = a.y - wall.y || 0.01
        const distance = Math.hypot(dx, dy)
        const need = a.r + wall.r + gap
        if (distance >= need) continue
        a.x = wall.x + (dx / distance) * need
        a.y = wall.y + (dy / distance) * need
      }
    }
  }
}

/** A small spring layout, run to rest, so that runes which are connected sit together. */
function spring(ids: string[], near: Map<string, Set<string>>, start: (id: string) => Spot, size: number): Map<string, Spot> {
  const points = ids.map((id, index) => {
    const random = seeded(seedOf(id))
    const from = start(id)
    // Begin on a ring, each in the direction it has on the saved map.
    const angle = Math.hypot(from.x, from.y) > 1 ? Math.atan2(from.y, from.x) : (index / ids.length) * TAU
    const far = 50 + random() * 6
    return { x: Math.cos(angle + random() * 0.6) * far, y: Math.sin(angle + random() * 0.6) * far }
  })
  const place = new Map(ids.map((id, index) => [id, index]))
  const pairs = ids.flatMap((id, i) =>
    [...(near.get(id) ?? [])].flatMap((other) => {
      const j = place.get(other)
      return j !== undefined && j > i ? [[i, j] as const] : []
    }),
  )
  for (let round = 0; round < 320; round++) {
    for (let i = 0; i < points.length; i++) {
      const p = points[i] as Spot
      for (let j = i + 1; j < points.length; j++) {
        const q = points[j] as Spot
        const dx = p.x - q.x
        // Names are wider than they are tall, so runes keep further apart up and down.
        const dy = (p.y - q.y) * 1.25
        const push = 25 / (dx * dx + dy * dy + 20)
        p.x += dx * push
        p.y += dy * push
        q.x -= dx * push
        q.y -= dy * push
      }
    }
    for (const [i, j] of pairs) {
      const p = points[i] as Spot
      const q = points[j] as Spot
      const dx = q.x - p.x
      const dy = q.y - p.y
      const distance = Math.hypot(dx, dy) || 1
      const pull = ((distance - 46) / distance) * 0.03
      p.x += dx * pull
      p.y += dy * pull
      q.x -= dx * pull
      q.y -= dy * pull
    }
    // What is connected to nothing here is still held, loosely.
    for (const p of points) {
      p.x *= 0.996
      p.y *= 0.996
    }
  }
  const middle = {
    x: points.reduce((sum, p) => sum + p.x, 0) / points.length,
    y: points.reduce((sum, p) => sum + p.y, 0) / points.length,
  }
  const far = Math.max(1, ...points.map((p) => Math.hypot(p.x - middle.x, p.y - middle.y)))
  const scale = Math.min(1.6, size / far)
  return new Map(
    ids.map((id, index) => {
      const p = points[index] as Spot
      return [id, { x: (p.x - middle.x) * scale, y: (p.y - middle.y) * scale }]
    }),
  )
}

function mean(spots: Spot[]): Spot {
  return {
    x: spots.reduce((sum, spot) => sum + spot.x, 0) / Math.max(1, spots.length),
    y: spots.reduce((sum, spot) => sum + spot.y, 0) / Math.max(1, spots.length),
  }
}

const known = new WeakMap<MapDocument, Map<boolean, SkyMap>>()

/** The whole sky for a map. `tall` stands it on its end, for a phone. */
export function layoutSky(map: MapDocument, tall: boolean): SkyMap {
  const before = known.get(map)?.get(tall)
  if (before) return before
  const sky: SkyMap = { areas: [], runes: new Map(), echoes: [], constellations: [] }
  const { constellations } = gather(map)
  const marks = new Map(map.landmarks.map((mark) => [mark.id, mark]))
  const near = neighboursOf(map.links, new Set(marks.keys()))
  const taken = new Map(constellations.flatMap((one) => one.memberIds.map((id) => [id, one.id] as const)))

  for (const look of areasFor(tall)) {
    const region = map.regions.find((one) => one.key === look.key)
    const box = region ? bounds(region) : { x: map.size / 2, y: map.size / 2, r: map.size / 2 }
    const local = (x: number, y: number): Spot => ({
      x: ((x - box.x) / box.r) * AREA_RADIUS * 0.9,
      y: ((y - box.y) / box.r) * AREA_RADIUS * 0.9,
    })
    const self = map.landmarks.find((mark) => mark.is_self && mark.life_area === look.key)
    // The owner's own star is the middle of the whole sky and nothing crowds it.
    const heart: Circle[] = self ? [{ x: 0, y: 0, r: 34 }] : []

    const here = constellations.filter((one) => one.area === look.key)
    const spots = new Map<string, Spot>()
    const circles = here.map((one) => {
      const saved = one.memberIds.flatMap((id) => {
        const mark = marks.get(id)
        return mark ? [local(mark.x, mark.y)] : []
      })
      return { ...mean(saved), r: reach(one.memberIds.length) }
    })
    settle(circles, ROOM, heart)
    here.forEach((one, index) => {
      const circle = circles[index] as Circle
      const inside = spring(
        one.memberIds,
        near,
        (id) => {
          const mark = marks.get(id)
          const saved = mark ? local(mark.x, mark.y) : circle
          return { x: saved.x - circle.x, y: saved.y - circle.y }
        },
        circle.r,
      )
      for (const [id, spot] of inside) spots.set(id, { x: circle.x + spot.x, y: circle.y + spot.y })
    })

    const loose = map.landmarks.filter((mark) => mark.life_area === look.key && !mark.is_self && !taken.has(mark.id))
    const twins = map.landmarks.flatMap((mark) =>
      mark.echoes.filter((echo) => echo.area === look.key).map((echo) => ({ mark, echo })),
    )
    const singles: Circle[] = [
      ...loose.map((mark) => ({ ...local(mark.x, mark.y), r: 0 })),
      ...twins.map(({ echo }) => ({ ...local(echo.x, echo.y), r: 0 })),
    ]
    settle(singles, APART, [...circles.map((circle) => ({ ...circle, r: circle.r - 8 })), ...heart], 120)

    // Everything is drawn a little smaller when it would not fit inside the area's light.
    const everything: Circle[] = [...circles, ...singles]
    const extent = Math.max(1, ...everything.map((one) => Math.hypot(one.x, one.y) + one.r))
    const fine = Math.min(1, (AREA_RADIUS * 0.92) / extent)
    const at = (spot: Spot): Spot => ({ x: look.x + spot.x * fine, y: look.y + spot.y * fine })

    sky.areas.push({
      ...look,
      name: region?.name ?? look.key,
      light: Math.max(0, Math.min(1, region?.light ?? 0)),
      fine,
    })
    here.forEach((one, index) => {
      const circle = circles[index] as Circle
      sky.constellations.push({ ...one, ...at(circle), r: circle.r * fine })
    })
    for (const mark of map.landmarks) {
      const spot = mark === self ? { x: 0, y: 0 } : spots.get(mark.id)
      if (!spot) continue
      sky.runes.set(mark.id, {
        id: mark.id,
        mark,
        area: look.key,
        constellation: taken.get(mark.id) ?? null,
        ...at(spot),
      })
    }
    loose.forEach((mark, index) => {
      sky.runes.set(mark.id, {
        id: mark.id,
        mark,
        area: look.key,
        constellation: null,
        ...at(singles[index] as Circle),
      })
    })
    twins.forEach(({ mark, echo }, index) => {
      sky.echoes.push({
        id: `${mark.id}@${echo.area}`,
        of: mark,
        area: look.key,
        ...at(singles[loose.length + index] as Circle),
      })
    })
  }
  const kept = known.get(map) ?? new Map<boolean, SkyMap>()
  kept.set(tall, sky)
  known.set(map, kept)
  return sky
}
