// Where the sky is looked at from, and how it travels.
import { ease } from './maths'

export interface Camera {
  /** The point of the sky in the middle of the view. */
  x: number
  y: number
  /** Pixels for one unit of the sky. */
  s: number
}

export interface Flight {
  /** How long it takes, in milliseconds. */
  duration: number
  /** Where the camera is, from 0 (setting off) to 1 (there). */
  at: (share: number) => Camera
}

const RHO = 1.3

/**
 * A smooth way from one view to another (van Wijk and Nuij, 2003): a long trip pulls back
 * first and then dives, so the eye keeps its bearings. `view` is the width in pixels the
 * trip is planned for.
 */
export function flight(from: Camera, to: Camera, view: number): Flight {
  const w0 = view / from.s
  const w1 = view / to.s
  const dx = to.x - from.x
  const dy = to.y - from.y
  const d2 = dx * dx + dy * dy
  const rho2 = RHO * RHO
  let length: number
  let path: (t: number) => Camera
  if (d2 < 1) {
    length = Math.abs(Math.log(w1 / w0)) / RHO
    path = (t) => ({ x: from.x + dx * t, y: from.y + dy * t, s: view / (w0 * Math.pow(w1 / w0, t)) })
  } else {
    const d1 = Math.sqrt(d2)
    const b0 = (w1 * w1 - w0 * w0 + rho2 * rho2 * d2) / (2 * w0 * rho2 * d1)
    const b1 = (w1 * w1 - w0 * w0 - rho2 * rho2 * d2) / (2 * w1 * rho2 * d1)
    const r0 = Math.log(Math.sqrt(b0 * b0 + 1) - b0)
    const r1 = Math.log(Math.sqrt(b1 * b1 + 1) - b1)
    length = (r1 - r0) / RHO
    path = (t) => {
      const s = t * length
      const share = (w0 / (rho2 * d1)) * (Math.cosh(r0) * Math.tanh(RHO * s + r0) - Math.sinh(r0))
      return {
        x: from.x + share * dx,
        y: from.y + share * dy,
        s: view / ((w0 * Math.cosh(r0)) / Math.cosh(RHO * s + r0)),
      }
    }
  }
  return {
    duration: Math.min(2600, Math.max(500, length * 620)),
    // The last step is exact, whatever rounding did on the way.
    at: (share) => (share >= 1 ? { ...to } : path(ease(Math.max(0, share)))),
  }
}

export function sane(camera: Camera): boolean {
  return Number.isFinite(camera.x) && Number.isFinite(camera.y) && Number.isFinite(camera.s) && camera.s > 0
}
