/**
 * Where each concept sits in the network view. A small force layout: concepts push
 * each other apart, a relationship pulls its two ends together, and everything leans
 * toward the middle. It starts from places worked out from the ids, with no random
 * number, so the same network is always drawn the same way.
 */
export interface Placed {
  x: number
  y: number
}

export const SIZE = 1000
const STEPS = 220
const MARGIN = 40

/** A number from 0 to 1 that depends only on the text. */
function unit(text: string): number {
  let hash = 2166136261
  for (let index = 0; index < text.length; index += 1) {
    hash ^= text.charCodeAt(index)
    hash = Math.imul(hash, 16777619)
  }
  return ((hash >>> 0) % 100000) / 100000
}

interface Point extends Placed {
  dx: number
  dy: number
}

export function layout(ids: string[], links: { from: string; to: string }[], steps = STEPS): Map<string, Placed> {
  const count = ids.length
  if (count === 0) return new Map()
  const points = new Map<string, Point>()
  for (const id of ids) {
    const angle = unit(id) * Math.PI * 2
    const reach = (0.15 + 0.3 * unit(`${id}:r`)) * SIZE
    points.set(id, { x: SIZE / 2 + Math.cos(angle) * reach, y: SIZE / 2 + Math.sin(angle) * reach, dx: 0, dy: 0 })
  }
  const all = [...points.values()]
  const pairs: [Point, Point][] = []
  for (const link of links) {
    const from = points.get(link.from)
    const to = points.get(link.to)
    if (from && to && from !== to) pairs.push([from, to])
  }
  // The distance at which two concepts neither push nor pull.
  const rest = Math.min(160, (SIZE * 0.8) / Math.sqrt(count))
  for (let step = 0; step < steps; step += 1) {
    const heat = (1 - step / steps) * rest
    for (const point of all) {
      point.dx = 0
      point.dy = 0
    }
    all.forEach((a, first) => {
      for (const [offset, b] of all.slice(first + 1).entries()) {
        let gapX = a.x - b.x
        let gapY = a.y - b.y
        let far = Math.hypot(gapX, gapY)
        if (far < 0.01) {
          // Two on the same spot part along a direction of their own.
          gapX = Math.cos(first + offset)
          gapY = Math.sin(first + offset)
          far = 1
        }
        const push = (rest * rest) / far
        a.dx += (gapX / far) * push
        a.dy += (gapY / far) * push
        b.dx -= (gapX / far) * push
        b.dy -= (gapY / far) * push
      }
    })
    for (const [a, b] of pairs) {
      const gapX = a.x - b.x
      const gapY = a.y - b.y
      const far = Math.max(0.01, Math.hypot(gapX, gapY))
      const pull = (far * far) / rest
      a.dx -= (gapX / far) * pull
      a.dy -= (gapY / far) * pull
      b.dx += (gapX / far) * pull
      b.dy += (gapY / far) * pull
    }
    for (const point of all) {
      // A lean toward the middle keeps unrelated concepts from drifting off.
      point.dx += (SIZE / 2 - point.x) * 0.002 * rest
      point.dy += (SIZE / 2 - point.y) * 0.002 * rest
      const move = Math.max(0.01, Math.hypot(point.dx, point.dy))
      const stride = Math.min(move, heat)
      point.x = Math.min(SIZE - MARGIN, Math.max(MARGIN, point.x + (point.dx / move) * stride))
      point.y = Math.min(SIZE - MARGIN, Math.max(MARGIN, point.y + (point.dy / move) * stride))
    }
  }
  return new Map([...points].map(([id, point]) => [id, { x: point.x, y: point.y }]))
}
