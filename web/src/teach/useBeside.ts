import { type RefObject, useLayoutEffect, useState } from 'react'

import { placeBeside, type Rect, type Side, type Spot } from './place'

/** What a hint points at. */
export interface Anchor {
  /** Every element it could be, the best kind first. Of one kind, the largest is taken. */
  at: readonly string[]
  order: readonly Side[]
  /** Something in the sky, which gets a ring of light around it. */
  ringed?: boolean
}

export interface Beside {
  spot: Spot
  /** What it points at, for the ring. */
  target: Rect
}

const EDGE = 12
/** Looked at again this often: the sky moves under the hint, and panels come and go. */
const LOOK_MS = 120

/** What a hint must not lie on. */
const TAKEN = '.topbar, .phone-top, .chapters, .map-side, .map-detail, .map-back, .map-corner, .ljos-dock, .tabbar'

const seen = (rect: DOMRect) =>
  rect.width > 0 && rect.right > EDGE && rect.left < window.innerWidth - EDGE && rect.bottom > EDGE && rect.top < window.innerHeight - EDGE

function find(anchor: Anchor, taken: readonly DOMRect[]): DOMRect | null {
  for (const selector of anchor.at) {
    const there = [...document.querySelectorAll(selector)]
      .map((element) => element.getBoundingClientRect())
      .filter(seen)
      .filter((rect) => {
        if (!anchor.ringed) return true
        // Under a panel it cannot be seen, so it is not what is pointed at.
        const cx = rect.left + rect.width / 2
        const cy = rect.top + rect.height / 2
        return !taken.some((one) => cx > one.left && cx < one.right && cy > one.top && cy < one.bottom)
      })
      .sort((a, b) => b.width - a.width)
    if (there[0]) return there[0]
  }
  return null
}

const same = (a: Beside | null, b: Beside | null) =>
  a === b ||
  (a !== null &&
    b !== null &&
    a.spot.side === b.spot.side &&
    Math.abs(a.spot.x - b.spot.x) + Math.abs(a.spot.y - b.spot.y) + Math.abs(a.spot.point - b.spot.point) < 1.5 &&
    Math.abs(a.target.left - b.target.left) + Math.abs(a.target.top - b.target.top) + Math.abs(a.target.width - b.target.width) < 1.5)

/** Keeps the hint beside what it explains. Null while that is nowhere to be seen. */
export function useBeside(hint: RefObject<HTMLElement | null>, anchor: Anchor | null): Beside | null {
  const [beside, setBeside] = useState<Beside | null>(null)
  useLayoutEffect(() => {
    if (!anchor) return
    const look = () => {
      const element = hint.current
      if (!element) return
      const taken = [...document.querySelectorAll(TAKEN)].map((one) => one.getBoundingClientRect())
      const target = find(anchor, taken)
      const size = { width: element.offsetWidth, height: element.offsetHeight }
      const room = { left: EDGE, top: EDGE, width: window.innerWidth - EDGE * 2, height: window.innerHeight - EDGE * 2 }
      const next = target && {
        spot: placeBeside(target, size, room, taken, anchor.order),
        target: { left: target.left, top: target.top, width: target.width, height: target.height },
      }
      setBeside((before) => (same(before, next) ? before : next))
    }
    look()
    const timer = window.setInterval(look, LOOK_MS)
    window.addEventListener('resize', look)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('resize', look)
    }
  }, [hint, anchor])
  return beside
}
