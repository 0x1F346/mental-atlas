import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import { LIFE_AREAS, NODE_TYPES } from '../api/generated/vocabulary'
import { AREA_RADIUS, areasFor } from './areas'
import { flight, sane, type Camera } from './camera'
import { SkyEngine, type Painter } from './engine'
import { GLYPHS } from './glyphs'
import { Dusk, DUSK_MS, OPENING, OPENING_MS, Opening, turnsOf, type Dawn, type Lit } from './opening'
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
  expect(trip.duration).toBeGreaterThanOrEqual(700)
  expect(trip.duration).toBeLessThanOrEqual(3200)
  for (let share = 0; share <= 1; share += 0.05) expect(sane(trip.at(share))).toBe(true)
})

test('a flight goes steadily towards its end, also when it moves the camera it set off from', () => {
  const trips: [Camera, Camera][] = [
    [
      { x: 0, y: 40, s: 0.33 },
      { x: 420, y: 80, s: 1 },
    ],
    [
      { x: 420, y: 80, s: 1 },
      { x: 500, y: 120, s: 4.6 },
    ],
    [
      { x: 500, y: 120, s: 4.6 },
      { x: -900, y: -300, s: 4.6 },
    ],
    [
      { x: 10, y: 10, s: 2 },
      { x: 10.2, y: 10, s: 0.4 },
    ],
  ]
  for (const [start, to] of trips) {
    // The view hands over its own camera and then moves it, step by step.
    const camera = { ...start }
    const trip = flight(camera, to, 780)
    const whole = Math.hypot(to.x - start.x, to.y - start.y)
    let left = whole
    for (let share = 0; share <= 1.0001; share += 1 / 64) {
      Object.assign(camera, trip.at(Math.min(1, share)))
      const now = Math.hypot(to.x - camera.x, to.y - camera.y)
      expect(now).toBeLessThanOrEqual(left + 1e-6)
      expect(now).toBeLessThanOrEqual(whole + 1e-6)
      left = now
    }
    expect(camera).toEqual(to)
  }
})

test('a flight sets off and lands gently', () => {
  const trip = flight({ x: 0, y: 0, s: 1 }, { x: 300, y: 0, s: 1 }, 900)
  const first = trip.at(0.02).x
  const middle = trip.at(0.51).x - trip.at(0.49).x
  const last = 300 - trip.at(0.98).x
  expect(first).toBeLessThan(middle / 20)
  expect(last).toBeLessThan(middle / 20)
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

/* --- The opening (D-124) ---------------------------------------------------------- */

const SIX_AREAS: Lit[] = [
  { x: -700, y: -300, glow: 0.4, weight: 11 },
  { x: 700, y: -300, glow: 0.9, weight: 26 },
  { x: 0, y: 0, glow: 0.2, weight: 3 },
  { x: -700, y: 300, glow: 0.5, weight: 18 },
  { x: 700, y: 300, glow: 0.5 },
  { x: 0, y: 600, glow: 0.7, weight: 13 },
]

/** Runs an opening frame by frame and says when each thing was first there, and when all there. */
function watchOpening(opening: Opening, atlas: boolean, frame = 16, most = 12_000) {
  const first = new Map<string, number>()
  const whole = new Map<string, number>()
  const seen: Dawn[] = []
  let clock = 0
  for (; clock < most && !(atlas ? opening.over : opening.skyOver); clock += frame) {
    opening.step(frame, atlas)
    const dawn = opening.dawn(SIX_AREAS)
    seen.push(dawn)
    const shares: Record<string, number> = {
      galaxies: dawn.far(0),
      'last galaxy': dawn.far(1),
      'stars in the middle': dawn.star(0),
      'stars at the edge': dawn.star(1),
      self: dawn.areas[2] ?? 0,
      fullest: dawn.areas[1] ?? 0,
      emptiest: dawn.areas[4] ?? 0,
      runes: dawn.runes === null ? 0 : dawn.runes >= 0 ? 1 : 0,
    }
    for (const [name, share] of Object.entries(shares)) {
      if (share > 0 && !first.has(name)) first.set(name, clock)
      if (share >= 1 && !whole.has(name)) whole.set(name, clock)
    }
  }
  return { first, whole, seen, clock }
}

test('the sky comes into being in order, slowly, and in under six seconds', () => {
  const { first, whole, clock } = watchOpening(new Opening(), true)
  const order = ['galaxies', 'stars in the middle', 'stars at the edge', 'fullest', 'emptiest', 'runes']
  const times = order.map((name) => first.get(name) ?? Infinity)
  expect(times).toEqual([...times].sort((a, b) => a - b))
  expect(new Set(times).size).toBe(order.length)
  // Nothing at all at first, and each part takes its time.
  expect(times[0]).toBeGreaterThanOrEqual(OPENING.dark)
  for (const name of ['galaxies', 'stars in the middle', 'self', 'fullest', 'emptiest']) {
    expect((whole.get(name) ?? 0) - (first.get(name) ?? 0), name).toBeGreaterThanOrEqual(400)
  }
  // The far sky is there before the life is.
  expect(whole.get('last galaxy')).toBeLessThanOrEqual(first.get('self') ?? 0)
  // The middle of the life is not ahead of the rest of it (D-127): it comes with the
  // fullest part, and the last part is under way long before the first is whole.
  expect(first.get('self')).toBe(first.get('fullest'))
  expect(whole.get('self')).toBe(whole.get('fullest'))
  expect(first.get('emptiest')).toBeLessThan((first.get('self') ?? 0) + 500)
  // Its own star does not come before it is there.
  expect(whole.get('self')).toBeLessThanOrEqual((first.get('runes') ?? 0) + OPENING.runes.each / 2)
  expect(clock).toBeGreaterThan(5000)
  expect(clock).toBeLessThanOrEqual(6000)
  expect(OPENING_MS).toBeLessThanOrEqual(6000)
})

test('every part of the opening comes steadily: nothing is there all at once, and nothing goes back', () => {
  const { seen } = watchOpening(new Opening(), true)
  const shares = (dawn: Dawn) => [dawn.haze, dawn.far(0.5), dawn.star(0.5), ...dawn.areas]
  seen.slice(1).forEach((dawn, index) => {
    const before = shares(seen[index] as Dawn)
    shares(dawn).forEach((share, which) => {
      expect(share).toBeGreaterThanOrEqual(before[which] ?? 0)
      expect(share - (before[which] ?? 0)).toBeLessThan(0.05)
    })
  })
})

test('a frame that took long slows the opening down and skips none of it', () => {
  const opening = new Opening()
  // The first frames set the sky up. However long they take, nothing has begun.
  for (let i = 0; i < 3; i++) opening.step(2500, true)
  expect(opening.dawn(SIX_AREAS).far(0)).toBe(0)
  expect(opening.dark).toBe(true)
  opening.step(3000, true)
  expect(opening.dark).toBe(true)
  expect(opening.dawn(SIX_AREAS).far(0)).toBe(0)
})

test('a press hurries what is still to come, and leaves none of it out', () => {
  const opening = new Opening()
  for (let i = 0; i < 40; i++) opening.step(16, true)
  opening.hurry()
  expect(opening.hurried).toBe(true)
  const { seen, clock } = watchOpening(opening, true)
  expect(clock).toBeLessThan(1200)
  // Each thing is still seen on its way in.
  for (const share of [(dawn: Dawn) => dawn.star(0.5), (dawn: Dawn) => dawn.areas[2] ?? 0, (dawn: Dawn) => dawn.areas[1] ?? 0]) {
    expect(seen.some((dawn) => share(dawn) > 0.05 && share(dawn) < 0.95)).toBe(true)
  }
})

test('away from the atlas the sky opens and the runes wait for it, at their own pace', () => {
  const opening = new Opening()
  const { clock } = watchOpening(opening, false)
  expect(opening.skyOver).toBe(true)
  expect(opening.over).toBe(false)
  expect(clock).toBeLessThan(5000)
  expect(opening.dawn(SIX_AREAS).runes).toBeNull()
  // A press on another page, long after, hurries nothing that has not begun.
  opening.hurry()
  opening.step(16, true)
  expect(opening.dawn(SIX_AREAS).runes).toBeLessThan(0)
  const { clock: runes } = watchOpening(opening, true)
  expect(runes).toBeGreaterThan(2000)
  expect(runes).toBeLessThan(3200)
})

test('the parts of the life come in one wave: the middle with the fullest, and the rest by how much they hold', () => {
  expect(turnsOf(SIX_AREAS)).toEqual([3, 0, 0, 1, 4, 2])
  // Where nothing says how full they are, the best known come first.
  expect(turnsOf(SIX_AREAS.map(({ x, y, glow }) => ({ x, y, glow })))).toEqual([4, 0, 0, 2, 3, 1])
  // And where there is no middle, as on a sky stood on its end may be, they simply follow each other.
  expect(turnsOf([{ x: 5, y: 0, glow: 0.1 }, { x: -5, y: 0, glow: 0.6 }])).toEqual([1, 0])
})

const BLANK = { width: 1000, height: 800, ox: 500, oy: 400, camera: { x: 0, y: 0, s: 0.3 }, whole: 0.3, dim: 1, near: 1, deep: 0, areas: [] }

test('the page waits in the dark while the sky opens, comes in over it, and is then left alone', () => {
  const frame = stubFrames()
  const engine = new SkyEngine()
  const unmount = engine.mount(document.createElement('canvas'))
  const page = () => document.documentElement.dataset.opening
  expect(page()).toBe('dark')
  expect(engine.opens).toBe(true)
  const step = vi.fn<Painter['step']>(() => BLANK)
  engine.attach({ step, paint: vi.fn() })
  let now = 1000
  const run = (ms: number) => {
    for (const end = now + ms; now < end; ) frame((now += 16))
  }
  run(OPENING.page.at - 200)
  expect(page()).toBe('dark')
  expect(step.mock.lastCall?.[2]?.runes).toBeNull()
  run(400)
  expect(page()).toBe('rising')
  run(OPENING.page.each)
  expect(page()).toBe('settling')
  run(OPENING.page.settle + 100)
  expect(page()).toBeUndefined()
  // The atlas is told how far the sky is for as long as it is coming, and no longer.
  expect(step.mock.lastCall?.[2]?.runes).toBeGreaterThan(0)
  run(3000)
  expect(engine.opens).toBe(false)
  expect(step.mock.lastCall?.[2]).toBeNull()
  unmount()
})

test('a press brings the page in at once, and leaving takes the dark with it', () => {
  const frame = stubFrames()
  const engine = new SkyEngine()
  const unmount = engine.mount(document.createElement('canvas'))
  let now = 1000
  for (let i = 0; i < 20; i++) frame((now += 16))
  expect(document.documentElement.dataset.opening).toBe('dark')
  window.dispatchEvent(new Event('keydown'))
  for (let i = 0; i < 40; i++) frame((now += 16))
  expect(document.documentElement.dataset.opening).toBe('rising quick')
  unmount()
  expect(document.documentElement.dataset.opening).toBeUndefined()
})

test('where nothing is to move, and in a session, the sky does not open: it is there', () => {
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  const still = new SkyEngine()
  const unmount = still.mount(document.createElement('canvas'))
  expect(still.opens).toBe(false)
  expect(document.documentElement.dataset.opening).toBeUndefined()
  unmount()
  vi.unstubAllGlobals()

  const frame = stubFrames()
  const engine = new SkyEngine()
  const leave = engine.mount(document.createElement('canvas'))
  frame(1000)
  expect(document.documentElement.dataset.opening).toBe('dark')
  engine.sleep()
  expect(engine.opens).toBe(false)
  expect(document.documentElement.dataset.opening).toBeUndefined()
  leave()
})

test('when everything is deleted the runes go out one after another, and the universe behind them stays', () => {
  const dusk = new Dusk()
  let before = dusk.dawn(6).runes ?? 0
  expect(before).toBe(OPENING.runes.spread + OPENING.runes.each)
  let steps = 0
  while (!dusk.over) {
    dusk.step(16)
    const now = dusk.dawn(6)
    expect(now.runes).toBeLessThan(before)
    expect([now.haze, now.far(1), now.star(1), ...now.areas]).toEqual([1, 1, 1, 1, 1, 1, 1, 1, 1])
    before = now.runes ?? 0
    steps += 1
  }
  expect(before).toBe(0)
  expect(steps).toBe(DUSK_MS / 16)
  // A machine that stops for a moment does not skip any of it.
  const slow = new Dusk()
  slow.step(5000)
  expect(slow.over).toBe(false)
})

test('with nothing to draw on, there is no fade to wait for', async () => {
  const sky = new SkyEngine()
  await expect(sky.fade()).resolves.toBeUndefined()
  expect(() => sky.wake()).not.toThrow()
})
