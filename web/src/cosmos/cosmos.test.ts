import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import { LIFE_AREAS, NODE_TYPES } from '../api/generated/vocabulary'
import { AREA_RADIUS, areasFor } from './areas'
import { flight, sane } from './camera'
import { SkyEngine, type Painter } from './engine'
import { GLYPHS } from './glyphs'
import { SHOOTING, starfall } from './void'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

test('a flight starts and ends exactly where it should, and a long one pulls back on the way', () => {
  const from = { x: 0, y: 0, s: 3 }
  const to = { x: 2000, y: -900, s: 3 }
  const trip = flight(from, to, 900)
  expect(trip.at(0)).toEqual({ x: expect.closeTo(0, 6), y: expect.closeTo(0, 6), s: expect.closeTo(3, 6) })
  expect(trip.at(1)).toEqual(to)
  expect(trip.at(0.5).s).toBeLessThan(1.5)
  expect(trip.duration).toBeGreaterThanOrEqual(500)
  expect(trip.duration).toBeLessThanOrEqual(2600)
  for (let share = 0; share <= 1; share += 0.05) expect(sane(trip.at(share))).toBe(true)
})

test('coming straight closer never leaves the spot', () => {
  const trip = flight({ x: 10, y: 10, s: 0.3 }, { x: 10, y: 10, s: 4 }, 900)
  expect(trip.at(0.4)).toMatchObject({ x: 10, y: 10 })
  expect(trip.at(0.4).s).toBeGreaterThan(0.3)
})

test('the six parts of a life lie apart, with Self in the middle, however the screen is held', () => {
  for (const tall of [false, true]) {
    const areas = areasFor(tall)
    expect(areas.map((area) => area.key)).toEqual([...LIFE_AREAS])
    expect(areas.find((area) => area.key === 'self')).toMatchObject({ x: 0, y: 0 })
    areas.forEach((one, index) => {
      for (const other of areas.slice(index + 1)) {
        expect(Math.hypot(one.x - other.x, one.y - other.y)).toBeGreaterThan(AREA_RADIUS * 1.9)
      }
    })
  }
})

test('every kind of concept has a rune of its own', () => {
  expect(new Set(NODE_TYPES.map((type) => GLYPHS[type])).size).toBe(NODE_TYPES.length)
})

test('a shooting star is rare, and never comes at a fixed beat', () => {
  const waits = Array.from({ length: 200 }, (_, index) => starfall(() => index / 200))
  expect(Math.min(...waits)).toBeGreaterThanOrEqual(SHOOTING.least)
  expect(Math.max(...waits)).toBeLessThanOrEqual(SHOOTING.most)
  expect(new Set(waits).size).toBe(200)
})

/** Runs the frames by hand. */
function stubFrames() {
  let next: FrameRequestCallback | null = null
  vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
    next = callback
    return 1
  })
  vi.stubGlobal('cancelAnimationFrame', () => {
    next = null
  })
  return (now: number) => {
    const run = next
    next = null
    run?.(now)
  }
}

let context: CanvasRenderingContext2D

beforeEach(() => {
  context = new Proxy({} as Record<string, unknown>, {
    get: (target, key) =>
      key in target
        ? target[key as string]
        : /Gradient$/.test(String(key))
          ? () => ({ addColorStop: () => undefined })
          : key === 'getImageData' || key === 'createImageData'
            ? (...size: number[]) => ({ data: new Uint8ClampedArray((size.at(-1) ?? 1) * (size.at(-2) ?? 1) * 4) })
            : () => undefined,
    set: (target, key, value) => {
      target[key as string] = value
      return true
    },
  }) as unknown as CanvasRenderingContext2D
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(((kind: string) =>
    kind === '2d' ? context : null) as never)
})

test('the atlas drives the sky while it is open, and nothing is drawn while the sky sleeps', () => {
  const frame = stubFrames()
  const engine = new SkyEngine()
  const canvas = document.createElement('canvas')
  const unmount = engine.mount(canvas)
  expect(engine.drawing).toBe(true)
  const painter: Painter = {
    step: vi.fn(() => ({
      width: 1000,
      height: 800,
      ox: 500,
      oy: 400,
      camera: { x: 0, y: 0, s: 0.3 },
      whole: 0.3,
      dim: 1,
      near: 1,
      deep: 0,
      areas: [],
    })),
    paint: vi.fn(),
  }
  // Behind a page the sky draws itself.
  frame(1000)
  const detach = engine.attach(painter)
  frame(1100)
  expect(painter.paint).toHaveBeenCalledTimes(1)

  const wake = engine.sleep()
  expect(canvas.style.visibility).toBe('hidden')
  frame(1200)
  expect(painter.paint).toHaveBeenCalledTimes(1)
  wake()
  expect(canvas.style.visibility).toBe('')
  frame(1300)
  expect(painter.paint).toHaveBeenCalledTimes(2)

  detach()
  frame(1400)
  expect(painter.paint).toHaveBeenCalledTimes(2)
  unmount()
  expect(engine.drawing).toBe(false)
})
