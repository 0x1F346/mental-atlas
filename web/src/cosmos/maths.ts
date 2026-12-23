// Small helpers shared by everything that draws the sky.

export type Colour = readonly [number, number, number]

export const TAU = Math.PI * 2

export function clamp(value: number, low = 0, high = 1): number {
  return Math.min(high, Math.max(low, value))
}

export function mix(from: number, to: number, share: number): number {
  return from + (to - from) * share
}

export function ease(t: number): number {
  return t * t * (3 - 2 * t)
}

/** Quick to set off and slow to arrive, as a thing is that opens out and comes to rest. */
export function arrive(t: number): number {
  return 1 - (1 - t) ** 3
}

/** Like `ease`, and gentler still at both ends: nothing sets off or lands with a jolt. */
export function glide(t: number): number {
  return t * t * t * (t * (t * 6 - 15) + 10)
}

export function rgba(colour: Colour, alpha: number): string {
  return `rgba(${colour[0]},${colour[1]},${colour[2]},${alpha})`
}

/** A colour moved towards white. */
export function pale(colour: Colour, share = 0.55): Colour {
  return [
    Math.round(mix(colour[0], 255, share)),
    Math.round(mix(colour[1], 255, share)),
    Math.round(mix(colour[2], 255, share)),
  ]
}

/** The same numbers every time for the same seed, so the sky never rearranges itself. */
export function seeded(seed: number): () => number {
  let state = Math.floor(Math.abs(seed)) % 2147483646 || 1
  return () => {
    state = (state * 16807) % 2147483647
    return (state - 1) / 2147483646
  }
}

export function seedOf(text: string): number {
  let hash = 2166136261
  for (let i = 0; i < text.length; i++) hash = Math.imul(hash ^ text.charCodeAt(i), 16777619)
  return hash >>> 0
}
