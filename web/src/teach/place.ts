// Where a hint stands: beside what it explains, with a small point towards it (D-180).
export interface Rect {
  left: number
  top: number
  width: number
  height: number
}

export type Side = 'above' | 'below' | 'left' | 'right'

export interface Spot {
  side: Side
  /** The hint's own left and top corner. */
  x: number
  y: number
  /** How far along that edge of the hint its point is. */
  point: number
}

const GAP = 16
/** The point keeps this far from the hint's round corners. */
const CORNER = 26

const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), Math.max(low, high))

const overlap = (a: Rect, b: Rect) =>
  Math.max(0, Math.min(a.left + a.width, b.left + b.width) - Math.max(a.left, b.left)) *
  Math.max(0, Math.min(a.top + a.height, b.top + b.height) - Math.max(a.top, b.top))

/**
 * The first side in `order` with room for all of it inside `room` and off everything in
 * `taken`. On each side it is centred on the target if it can be, and else lined up with one
 * of its edges. With no free place, the one that covers least.
 */
export function placeBeside(
  target: Rect,
  size: { width: number; height: number },
  room: Rect,
  taken: readonly Rect[],
  order: readonly Side[],
): Spot {
  const middle = { x: target.left + target.width / 2, y: target.top + target.height / 2 }
  const right = room.left + room.width - size.width
  const bottom = room.top + room.height - size.height
  let best: { spot: Spot; cost: number } | null = null
  for (const side of order) {
    const upright = side === 'above' || side === 'below'
    const [at, long, reach] = upright ? [middle.x, size.width, target.width / 2] : [middle.y, size.height, target.height / 2]
    // The point has to be able to reach the middle of the target from every one of these.
    const out = Math.max(reach, CORNER)
    for (const along of [at - long / 2, at + out - long, at - out]) {
      const x = clamp(upright ? along : side === 'left' ? target.left - GAP - size.width : target.left + target.width + GAP, room.left, right)
      const y = clamp(!upright ? along : side === 'above' ? target.top - GAP - size.height : target.top + target.height + GAP, room.top, bottom)
      const box = { left: x, top: y, ...size }
      // Pushed back over what it explains is as bad as over anything else.
      const cost = overlap(box, target) + taken.reduce((sum, other) => sum + overlap(box, other), 0)
      if (best && cost >= best.cost) continue
      const point = upright ? clamp(middle.x - x, CORNER, size.width - CORNER) : clamp(middle.y - y, CORNER, size.height - CORNER)
      best = { spot: { side, x: Math.round(x), y: Math.round(y), point: Math.round(point) }, cost }
      if (cost === 0) return best.spot
    }
  }
  return best?.spot ?? { side: 'below', x: room.left, y: room.top, point: CORNER }
}
