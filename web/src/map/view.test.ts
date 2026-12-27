import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import { OPENING, type Dawn } from '../cosmos/opening'
import { nameOf, nameOfConstellation, rowsOf } from './paint'
import { buildScene } from './scene'
import { mapOf, mark, propsOf, ring } from './testMap'
import type { MapRendererProps, Place } from './types'
import { MapView, overlaps, samePlace, type Box } from './view'

const { marks, links } = ring('r', 6)
const MAP = mapOf([...marks, mark('guess', { life_area: 'family', is_hypothesis: true, status: 'hypothesis' })], links)
const CLEAR = { left: 400, top: 60, right: 0, bottom: 0 }

function open(props: Partial<MapRendererProps> = {}, clear = CLEAR) {
  const places: [Place, number][] = []
  const view = new MapView((place, depth) => places.push([place, depth]))
  view.show(buildScene(propsOf(MAP, props), false), 0)
  view.resize(1440, 900, clear)
  let now = 1000
  /** Lets time pass until the view has come to rest. */
  const rest = (still = false) => {
    for (let i = 0; i < 400; i++) view.step((now += 16), still)
  }
  return { view, places, rest }
}

test('the whole sky fits beside the panel', () => {
  const { view } = open()
  for (const area of view.scene?.sky.areas ?? []) {
    expect(view.inSight(view.sx(area.x), view.sy(area.y)), area.key).toBe(true)
  }
})

test('going to an area, to a constellation and back out again reports each place once', () => {
  const { view, places, rest } = open()
  view.go({ level: 'area', area: 'work' })
  rest()
  view.go({ level: 'constellation', area: 'work', id: 'around:r0' })
  rest()
  expect(view.up()).toBe(true)
  rest()
  expect(view.up()).toBe(true)
  rest()
  expect(view.up()).toBe(false)
  const levels = places.map(([place]) => place.level).filter((level, index, all) => level !== all[index - 1])
  expect(levels).toEqual(['area', 'constellation', 'area', 'universe'])
  // By the end the buttons are those for the whole sky.
  expect(places.at(-1)?.[1]).toBe(0)
})

test('a chosen rune comes to rest in the middle of what the panel leaves free', () => {
  const { view, rest } = open({ selectedNodeId: 'r3' })
  const rune = view.scene?.selected
  if (!rune) throw new Error('nothing selected')
  view.goToRune(rune)
  rest()
  expect(view.sx(rune.x)).toBeCloseTo((400 + 1440) / 2, 0)
  expect(view.sy(rune.y)).toBeCloseTo((60 + 900) / 2, 0)
  expect(view.detail('work')).toBeGreaterThan(0.9)
})

test('with reduced motion the view is there at the next frame', () => {
  const { view } = open()
  view.go({ level: 'area', area: 'family' })
  expect(view.flying).toBe(true)
  view.step(2000, true)
  expect(view.flying).toBe(false)
  const family = view.scene?.sky.areas.find((area) => area.key === 'family')
  expect([view.camera.x, view.camera.y]).toEqual([family?.x, family?.y])
})

/** Where a point of the sky is on the screen, frame by frame, until the view is at rest. */
function watch(view: MapView, point: { x: number; y: number }, from = 5000, frames = 400) {
  const seen: { x: number; y: number; s: number }[] = []
  let now = from
  for (let i = 0; i < frames; i++) {
    view.step((now += 16), false)
    seen.push({ x: view.sx(point.x), y: view.sy(point.y), s: view.camera.s })
    if (!view.flying && i > 2) break
  }
  return { seen, now }
}

const stepsOf = (seen: { x: number; y: number }[]) =>
  seen.slice(1).map((one, index) => Math.hypot(one.x - (seen[index]?.x ?? 0), one.y - (seen[index]?.y ?? 0)))

test('what is gone to comes steadily to the middle: it never passes it, and never jumps', () => {
  const { view, rest } = open()
  rest()
  const scene = view.scene
  const rune = scene?.byId.get('r3')
  const work = scene?.sky.areas.find((area) => area.key === 'work')
  if (!rune || !work) throw new Error('nothing to go to')
  const middle = { x: (400 + 1440) / 2, y: (60 + 900) / 2 }
  const ways: [() => void, { x: number; y: number }][] = [
    [() => view.go({ level: 'area', area: 'work' }), work],
    [() => view.go({ level: 'constellation', area: 'work', id: 'around:r0' }), view.scene?.sky.constellations[0] ?? work],
    [() => view.goToRune(rune), rune],
    [() => view.go({ level: 'universe' }), { x: view.whole.x, y: view.whole.y }],
  ]
  let now = 5000
  for (const [set, target] of ways) {
    const from = Math.hypot(view.sx(target.x) - middle.x, view.sy(target.y) - middle.y)
    set()
    const { seen, now: then } = watch(view, target, now)
    now = then
    let left = from
    for (const one of seen) {
      const away = Math.hypot(one.x - middle.x, one.y - middle.y)
      // Coming closer makes everything grow, so a little is allowed, and never a flight off the screen.
      expect(away).toBeLessThanOrEqual(Math.max(left, from) + 2)
      left = away
    }
    expect(left).toBeLessThan(0.5)
    const steps = stepsOf(seen)
    const widest = Math.max(...steps)
    // It lands softly: the last steps are the smallest, and no step is a leap.
    expect(steps.at(-1) ?? 0).toBeLessThan(Math.max(0.5, widest / 10))
    expect(widest).toBeLessThan(Math.max(8, from / 6))
    expect(seen.length).toBeGreaterThan(40)
  }
})

test('going elsewhere in mid-flight keeps the speed it had, and does not jolt', () => {
  const { view, rest } = open()
  rest()
  const areas = view.scene?.sky.areas ?? []
  const [work, family] = [areas.find((area) => area.key === 'work'), areas.find((area) => area.key === 'family')]
  if (!work || !family) throw new Error('no areas')
  view.go({ level: 'area', area: 'work' })
  let now = 9000
  const seen: { x: number; y: number }[] = []
  const frame = () => {
    view.step((now += 16), false)
    seen.push({ x: view.sx(work.x), y: view.sy(work.y) })
  }
  for (let i = 0; i < 24; i++) frame()
  view.go({ level: 'area', area: 'family' })
  for (let i = 0; i < 300 && (view.flying || i < 3); i++) frame()
  const steps = stepsOf(seen)
  // The step after the turn is close to the one before it: no stop, no leap.
  const [before, after] = [steps[22] ?? 0, steps[23] ?? 0]
  expect(before).toBeGreaterThan(1)
  expect(Math.abs(after - before)).toBeLessThan(before * 0.35)
  steps.slice(1).forEach((step, index) => expect(Math.abs(step - (steps[index] ?? 0))).toBeLessThan(6))
  expect(view.sx(family.x)).toBeCloseTo((400 + 1440) / 2, 0)
})

test('a panel that opens in mid-flight moves the middle without a jump', () => {
  const { view, rest } = open()
  rest()
  const work = view.scene?.sky.areas.find((area) => area.key === 'work')
  if (!work) throw new Error('no area')
  view.go({ level: 'area', area: 'work' })
  let now = 9000
  const seen: { x: number; y: number }[] = []
  const frame = () => {
    view.step((now += 16), false)
    seen.push({ x: view.sx(work.x), y: view.sy(work.y) })
  }
  for (let i = 0; i < 20; i++) frame()
  view.resize(1440, 900, { ...CLEAR, left: 700, top: 140 })
  for (let i = 0; i < 400 && (view.flying || i < 60); i++) frame()
  const steps = stepsOf(seen)
  steps.slice(1).forEach((step, index) => expect(Math.abs(step - (steps[index] ?? 0))).toBeLessThan(6))
  expect(view.sx(work.x)).toBeCloseTo((700 + 1440) / 2, 0)
  expect(view.sy(work.y)).toBeCloseTo((140 + 900) / 2, 0)
  // At rest, one that goes away uncovers more sky and does not move it (D-156).
  view.resize(1440, 900, CLEAR)
  for (let i = 0; i < 80; i++) frame()
  expect(view.flying).toBe(false)
  expect(view.sx(work.x)).toBeCloseTo((700 + 1440) / 2, 0)
  // One that comes back over it is made room for.
  view.resize(1440, 900, { ...CLEAR, right: 400 })
  expect(view.sx(work.x)).toBeCloseTo((700 + 1440) / 2, 0)
  for (let i = 0; i < 400 && (view.flying || i < 3); i++) frame()
  expect(Math.max(...stepsOf(seen.slice(-200)))).toBeLessThan(40)
})

test('a rune whose card opens with the click comes to its place in one movement', () => {
  const { view, rest } = open()
  view.go({ level: 'constellation', area: 'work', id: 'around:r0' })
  rest()
  const rune = view.scene?.byId.get('r3')
  if (!rune) throw new Error('no rune')
  const goal = { x: (400 + 1440 - 420) / 2, y: (60 + 900) / 2 }
  // As React does it: the rune is gone to, and the card takes its room before the next frame.
  view.goToRune(rune)
  view.resize(1440, 900, { ...CLEAR, right: 420 })
  const { seen } = watch(view, rune, 20000)
  let left = Infinity
  for (const one of seen) {
    const away = Math.hypot(one.x - goal.x, one.y - goal.y)
    expect(away).toBeLessThanOrEqual(left + 0.5)
    left = away
  }
  expect(left).toBeLessThan(0.5)
})

test('several runes are fitted into view together', () => {
  const { view, rest } = open()
  const runes = ['r1', 'guess'].map((id) => view.scene?.byId.get(id)).filter((rune) => rune !== undefined)
  view.fit(runes)
  rest()
  for (const rune of runes) expect(view.inSight(view.sx(rune.x), view.sy(rune.y))).toBe(true)
})

test('coming closer by hand keeps the point under the pointer still, and says where it has come to', () => {
  const { view, places, rest } = open()
  const work = view.scene?.sky.areas.find((area) => area.key === 'work')
  if (!work) throw new Error('no area')
  const [x, y] = [view.sx(work.x), view.sy(work.y)]
  while (view.nearness < 0.9) view.zoomBy(1.2, x, y)
  expect([view.sx(work.x), view.sy(work.y)]).toEqual([expect.closeTo(x, 5), expect.closeTo(y, 5)])
  rest()
  expect(places.at(-1)?.[0]).toEqual({ level: 'area', area: 'work' })
  // There is an end to it, in both directions.
  for (let i = 0; i < 80; i++) view.zoomBy(2)
  const deepest = view.camera.s
  view.zoomBy(2)
  expect(view.camera.s).toBe(deepest)
  for (let i = 0; i < 80; i++) view.zoomBy(0.5)
  expect(view.camera.s).toBeGreaterThan(view.whole.s * 0.6)
})

test('a window that changes size keeps the whole sky whole, and a close view close', () => {
  const { view, rest } = open()
  view.resize(800, 600, { ...CLEAR, left: 0 })
  expect(view.camera).toEqual(view.whole)
  view.go({ level: 'area', area: 'work' })
  rest()
  const near = view.nearness
  view.resize(1200, 900, { ...CLEAR, left: 0 })
  expect(view.nearness).toBeCloseTo(near, 1)
})

test('places are compared by where they are', () => {
  expect(samePlace({ level: 'universe' }, { level: 'universe' })).toBe(true)
  expect(samePlace({ level: 'area', area: 'work' }, { level: 'area', area: 'self' })).toBe(false)
  expect(samePlace({ level: 'constellation', area: 'work', id: 'a' }, { level: 'constellation', area: 'work', id: 'b' })).toBe(false)
  expect(samePlace({ level: 'area', area: 'work' }, { level: 'universe' })).toBe(false)
})

test('a hypothesis says so in the words under it, a rune and a constellation alike', () => {
  expect(nameOf({ mark: mark('shame', { is_hypothesis: true }) })).toEqual({ text: 'shame', tag: 'Hypothesis' })
  expect(nameOf({ mark: mark('shame') })).toEqual({ text: 'shame' })
  expect(nameOfConstellation({ label: 'Being on call', guess: true })).toEqual({ text: 'Being on call', tag: 'Hypothesis' })
})

test('a long name is broken at its spaces', () => {
  expect(rowsOf('dread')).toEqual(['dread'])
  expect(rowsOf('the kitchen table talk with Mum')).toEqual(['the kitchen table', 'talk with Mum'])
  const rows = rowsOf('a very long belief that goes on for a good while longer than anybody can read')
  expect(rows).toHaveLength(3)
  expect(rows.at(-1)).toMatch(/…$/)
})

/** A canvas that only remembers what was written on it, and where, and which lights and rings were put on it. */
function notebook() {
  const written: { text: string; box: Box; alpha: number }[] = []
  const lights: { x: number; alpha: number }[] = []
  const rings: { x: number; alpha: number }[] = []
  let font = 16
  const state: Record<string, unknown> = {}
  const g = new Proxy(state, {
    get(target, key) {
      if (key === 'measureText') return (text: string) => ({ width: text.length * font * 0.5 })
      if (key === 'fillText') {
        return (text: string, x: number, y: number) =>
          written.push({ text, alpha: parseFloat(String(state.fillStyle).split(',').at(-1) ?? ''), box: { x: x - text.length * font * 0.25, y: y - font * 0.8, w: text.length * font * 0.5, h: font } })
      }
      if (key === 'createLinearGradient' || key === 'createRadialGradient') return () => ({ addColorStop: () => undefined })
      if (key === 'drawImage') return (_image: unknown, x: number) => lights.push({ x, alpha: Number(state.globalAlpha) })
      if (key === 'arc') return (x: number) => rings.push({ x, alpha: Number(state.globalAlpha) })
      return key in target ? target[key as string] : () => undefined
    },
    set(target, key, value) {
      if (key === 'font') font = parseFloat(String(value))
      target[key as string] = value
      return true
    },
  }) as unknown as CanvasRenderingContext2D
  return { g, written, lights, rings }
}

beforeEach(() => vi.stubGlobal('Path2D', vi.fn()))
afterEach(() => vi.unstubAllGlobals())

test('close up every rune of a constellation is named, no name lies on another, and a guess is marked', () => {
  const guesses = ring('g', 8, { is_hypothesis: true, status: 'hypothesis' })
  const { view, rest } = open({ document: mapOf(guesses.marks, guesses.links) })
  view.go({ level: 'constellation', area: 'work', id: 'around:g0' })
  rest()
  const { g, written } = notebook()
  view.paint(g, 0)
  const names = written.filter((one) => /^g\d$/.test(one.text))
  expect(names.map((one) => one.text).sort()).toEqual(guesses.marks.map((one) => one.id))
  expect(written.filter((one) => one.text === 'Hypothesis')).toHaveLength(8)
  names.forEach((one, index) => {
    for (const other of names.slice(index + 1)) expect(overlaps(one.box, other.box, 0), `${one.text} ${other.text}`).toBe(false)
  })
})

test('what is over is faint, until it is chosen or everything is asked for', () => {
  const some = ring('g', 5)
  const past = some.marks.map((one) => (one.id === 'g2' ? { ...one, over: 'resolved' as const } : one))
  const strength = (marks: typeof past, selectedNodeId: string | null = null, everything = false) => {
    const { view, rest } = open({ document: mapOf(marks, some.links), selectedNodeId, everything })
    view.go({ level: 'constellation', area: 'work', id: 'around:g0' })
    rest()
    const { g, written } = notebook()
    view.paint(g, 0)
    return written.find((one) => one.text === 'g2')?.alpha ?? 0
  }
  expect(strength(past)).toBeGreaterThan(0)
  expect(strength(past)).toBeLessThan(strength(some.marks))
  expect(strength(past, 'g2')).toBeCloseTo(strength(some.marks, 'g2'))
  expect(strength(past, null, true)).toBeCloseTo(strength(some.marks))
})

test('what is pointed at lights up over some frames, and fades again when it is left', () => {
  const { view, rest } = open()
  view.go({ level: 'constellation', area: 'work', id: 'around:r0' })
  rest()
  let now = 50000
  /** How strongly the name of the rune is written: the box of words takes its place. */
  const name = (frames: number, still = false) => {
    for (let i = 0; i < frames; i++) view.step((now += 16), still)
    const { g, written } = notebook()
    view.paint(g, 0)
    return written.find((one) => one.text === 'r3')?.alpha ?? 0
  }
  const full = name(1)
  expect(full).toBeGreaterThan(0.5)
  view.point('rune:r3')
  const begun = name(2)
  expect(begun).toBeLessThan(full)
  expect(begun).toBeGreaterThan(full * 0.4)
  expect(name(60)).toBe(0)
  view.point(null)
  const leaving = name(4)
  expect(leaving).toBeGreaterThan(0)
  expect(leaving).toBeLessThan(full * 0.6)
  expect(name(120)).toBeCloseTo(full, 1)
  // With reduced motion there is no way in between.
  view.point('rune:r3')
  expect(name(1, true)).toBe(0)
})

test('what is over is as faint in its second part of life', () => {
  const second = (over: 'past' | null, everything = false) => {
    const dana = mark('dana', { ...(over && { over }), echoes: [{ area: 'family', x: 700, y: 300 }] })
    const { view, rest } = open({ document: mapOf([dana]), everything })
    rest()
    const { g, rings } = notebook()
    view.paint(g, 0)
    const echo = view.scene?.echoes[0]
    return rings.find((one) => Math.abs(one.x - view.sx(echo?.x ?? 0)) < 1)?.alpha ?? 0
  }
  expect(second('past')).toBeGreaterThan(0)
  expect(second('past')).toBeLessThan(second(null))
  expect(second('past', true)).toBeCloseTo(second(null))
})

test('a constellation steps back once most of what it holds is over', () => {
  const some = ring('g', 5)
  const over = (count: number, everything = false) => {
    const marks = some.marks.map((one, index) => (index < count ? { ...one, over: 'past' as const } : one))
    return buildScene(propsOf(mapOf(marks, some.links), { everything }), false).constellations[0]?.strength
  }
  expect(over(2)).toBe(1)
  expect(over(3)).toBeLessThan(1)
  expect(over(3, true)).toBe(1)
})

test('names that would lie on each other are left out, the less said ones first', () => {
  const long = (index: number) => `a name of length ${index}`
  const crowd = ring('g', 12)
  const map = mapOf(
    crowd.marks.map((one, index) => ({ ...one, name: long(index) })),
    crowd.links,
  )
  const { view } = open({ document: map })
  view.go({ level: 'constellation', area: 'work', id: 'around:g0' })
  view.step(2000, true)
  // Far enough out for the names to be in each other's way, near enough for them to be drawn.
  while (view.detail('work') > 0.62) view.zoomBy(0.95)
  view.step(3000, true)
  const { g, written } = notebook()
  view.paint(g, 0)
  const names = written.filter((one) => one.text.startsWith('a name'))
  expect(names.length).toBeGreaterThan(3)
  expect(names.length).toBeLessThan(12)
  expect(names.map((one) => one.text)).toContain(long(0))
  names.forEach((one, index) => {
    for (const other of names.slice(index + 1)) expect(overlaps(one.box, other.box, 0), `${one.text} ${other.text}`).toBe(false)
  })
})

test('while the sky comes into being a part of the life has no name before it is there, and no rune is lit before its turn', () => {
  const { view } = open()
  const areas = view.scene?.sky.areas ?? []
  const work = areas.findIndex((area) => area.key === 'work')
  let now = 1000
  /** What is on the sky once the opening has come this far. */
  const at = (runes: number | null, there: (index: number) => number) => {
    const dawn: Dawn = { haze: 1, far: () => 1, star: () => 1, areas: areas.map((_, index) => there(index)), runes }
    view.step((now += 16), false, dawn)
    const { g, written, lights } = notebook()
    view.paint(g, 0)
    return { words: written.map((one) => one.text), lights: lights.length }
  }
  // The far sky is there and nothing of the life yet.
  expect(at(null, () => 0)).toEqual({ words: [], lights: 0 })
  // Work has come, the others have not: only it is named, and its runes still wait.
  expect(at(null, (index) => (index === work ? 1 : 0))).toEqual({ words: ['Work & Interests'], lights: 0 })
  expect(at(-200, () => 1).lights).toBe(0)
  // The fullest part first: the six of Work are lit while the one in Family still waits.
  expect(at(OPENING.runes.each * 1.2, () => 1).lights).toBe(6)
  expect(at(OPENING.runes.spread + OPENING.runes.each, () => 1).lights).toBe(7)
  // Once it is over, everything is simply there.
  view.step((now += 16), false, null)
  const { g, lights } = notebook()
  view.paint(g, 0)
  expect(lights).toHaveLength(7)
})

test('what is written over the runes waits while the sky comes into being, and comes after it', () => {
  const { view } = open()
  const frame = document.createElement('div')
  view.collect(frame)
  const dawn: Dawn = { haze: 1, far: () => 1, star: () => 1, areas: [], runes: null }
  let now = 1000
  view.step((now += 16), false, null)
  expect(frame.className).toBe('')
  view.step((now += 16), false, dawn)
  view.step((now += 16), false, { ...dawn, runes: 300 })
  expect(frame.className).toBe('dawning')
  view.step((now += 16), false, null)
  expect(frame.className).toBe('dawned')
  view.step((now += 400), false, null)
  expect(frame.className).toBe('dawned')
  view.step(now + 400, false, null)
  expect(frame.className).toBe('')
})

test('from far away the parts of life are named and the runes are only stars', () => {
  const { view, rest } = open()
  rest()
  const { g, written } = notebook()
  view.paint(g, 0)
  const words = written.map((one) => one.text)
  expect(words).toContain('Work & Interests')
  expect(words).toContain('Friendships')
  expect(words).not.toContain('r0')
})

/** jsdom has no pointer events of its own, so these are mouse events that say whose they are. */
function pointer(type: string, x: number, y: number, more: { buttons?: number; kind?: string } = {}) {
  const event = new MouseEvent(type, { clientX: x, clientY: y, buttons: more.buttons ?? 0, bubbles: true })
  return Object.assign(event, { pointerId: 1, pointerType: more.kind ?? 'mouse' })
}

test('a mouse let go of outside the sky does not drag it when it comes back', () => {
  const { view } = open()
  const frame = document.createElement('div')
  frame.setPointerCapture = () => undefined
  const stop = view.listen(frame)
  const at = () => [view.sx(0), view.sy(0)]
  view.zoomBy(3)
  const before = at()
  frame.dispatchEvent(pointer('pointerdown', 700, 400, { buttons: 1 }))
  frame.dispatchEvent(pointer('pointermove', 697, 400, { buttons: 1 }))
  // Let go of over the panel: the frame hears nothing of it.
  frame.dispatchEvent(pointer('pointermove', 720, 430))
  frame.dispatchEvent(pointer('pointermove', 900, 600))
  expect(at()).toEqual(before)
  // With the button down it moves, and so does a finger, which has no buttons to speak of.
  frame.dispatchEvent(pointer('pointerdown', 700, 400, { buttons: 1 }))
  frame.dispatchEvent(pointer('pointermove', 760, 400, { buttons: 1 }))
  expect(at()).not.toEqual(before)
  frame.dispatchEvent(pointer('pointerup', 760, 400))
  const moved = at()
  frame.dispatchEvent(pointer('pointerdown', 700, 400, { kind: 'touch' }))
  frame.dispatchEvent(pointer('pointermove', 640, 400, { kind: 'touch' }))
  expect(at()).not.toEqual(moved)
  stop()
})

test('every point of the sky belongs to the part of life nearest to it', () => {
  const { view } = open()
  for (const area of view.scene?.sky.areas ?? []) expect(view.areaAt(view.sx(area.x), view.sy(area.y))).toBe(area.key)
  for (let x = 410; x < 1440; x += 100) {
    for (let y = 70; y < 900; y += 100) expect(view.areaAt(x, y), `${x},${y}`).not.toBeNull()
  }
})
