// Where the sky is looked at from, how it gets somewhere else, and where on the screen
// everything lies. It keeps the real buttons of the map on top of what the canvas draws.
import { AREA_RADIUS } from '../cosmos/areas'
import { flight, sane, type Camera, type Flight } from '../cosmos/camera'
import type { Painter } from '../cosmos/engine'
import { clamp } from '../cosmos/maths'
import type { Dawn } from '../cosmos/opening'
import type { SkyView } from '../cosmos/void'
import type { LifeArea } from '../api/generated/vocabulary'
import type { SkyRune } from './layout'
import { SkyPainter } from './paint'
import { glyphRadius, type Scene, type ShownConstellation, type Thread } from './scene'
import type { Clear, Place } from './types'

/** Before the frame has been measured (and in tests). */
export const FALLBACK_SIZE = { width: 1000, height: 800 }
/** At or below this width the sky is laid out for a phone. */
export const PHONE = 760
/** How much of the sky one life area and one constellation fill, in its own units. */
const AREA_SPAN = 770
const CONSTELLATION_SPAN = 215
const LEAST_CLOSE = 380
/** A press that moves less than this is a click and not a drag. */
const DRAG_PX = 6
const EDGE = 1900
/** The key of the box of words, as it stands in its `data-at`. */
export const WORDS = 'words'
/** For how long a trip begun in mid-flight still carries the speed the camera had. */
const CARRY_MS = 450
/** How long the words over the runes take to come, once the sky is whole. Matches `.dawned` in the style sheet. */
const WORDS_MS = 700
/** How far the line of a tension bends away from the straight one. */
export const TENSION_BEND = 0.12

export const NO_CLEAR: Clear = { left: 0, top: 0, right: 0, bottom: 0 }

export interface Box {
  x: number
  y: number
  w: number
  h: number
}

/** Room for a sign at the edge or on a line, in the order in which signs are given room. */
export function overlaps(a: Box, b: Box, gap = 4): boolean {
  return a.x < b.x + b.w + gap && a.x + a.w + gap > b.x && a.y < b.y + b.h + gap && a.y + a.h + gap > b.y
}

export function samePlace(a: Place, b: Place): boolean {
  return (
    a.level === b.level &&
    (a.level === 'universe' ||
      (b.level !== 'universe' && a.area === b.area && (a.level === 'area' || (b.level === 'constellation' && a.id === b.id))))
  )
}

type Bend = readonly [number, number, number, number, number, number]

/** A point along a bent line, `t` from 0 to 1. */
export function along(bend: Bend, t: number): [number, number] {
  const u = 1 - t
  return [
    u * u * bend[0] + 2 * t * u * bend[2] + t * t * bend[4],
    u * u * bend[1] + 2 * t * u * bend[3] + t * t * bend[5],
  ]
}

interface Placed {
  element: HTMLElement
  x: number
  y: number
}

/** How fast the camera moves, for each millisecond. `z` is of the logarithm of its scale. */
interface Speed {
  x: number
  y: number
  z: number
}

const AT_REST: Speed = { x: 0, y: 0, z: 0 }

interface Trip {
  path: Flight
  share: number
  /** The speed the camera had when this trip took over from another, and for how long. */
  carry: Speed | null
  age: number
}

export class MapView implements Painter {
  width = FALLBACK_SIZE.width
  height = FALLBACK_SIZE.height
  clear: Clear = NO_CLEAR
  readonly camera: Camera = { x: 0, y: 0, s: 0 }
  scene: Scene | null = null
  place: Place = { level: 'universe' }
  /** What the pointer or the keyboard rests on: `rune:<id>`, `area:<key>` or `constellation:<id>`. */
  hovered: string | null = null
  private readonly watchers = new Set<() => void>()
  /** What the box of words in the sky is about, by the same kind of key. */
  private told: string | null = null
  /** How far along a life the map is, eased, for the slide of the far stars. */
  era = 0
  /** Boxes taken by the buttons that carry words, so the drawn names keep clear of them. */
  taken: Box[] = []
  /** Where the runes that are lit, and the names under them, will most likely be. */
  private kept: Box[] = []
  /** Set by a press that turned into a drag, until the click it ends in has been stopped. */
  private dragged = false
  private trip: Trip | null = null
  private speed: Speed = AT_REST
  /** Where the trip under way leads, worked out again if the window changes on the way. */
  private aim: (() => Camera | null) | null = null
  private eraGoal = 0
  private last = 0
  /** Whether it has been drawn yet. */
  private seen = false
  private readonly painter = new SkyPainter()
  private elements = new Map<string, Placed>()
  /** The frame the buttons are in. */
  private frame: HTMLElement | null = null
  /** Whether what is written over the runes waits for them, or when it stopped waiting. */
  private held: 'waiting' | number | null = null
  private sizes = new WeakMap<HTMLElement, { w: number; h: number }>()
  private stale = true
  private readonly pointers = new Map<string, { x: number; y: number }>()
  private pinch = 0
  private travelled = 0

  private depth = 0
  private readonly arrived: (place: Place, depth: number) => void

  constructor(arrived: (place: Place, depth: number) => void) {
    this.arrived = arrived
  }

  /* --- The screen ------------------------------------------------------------- */

  get phone(): boolean {
    return this.width <= PHONE
  }

  get ox(): number {
    return (this.clear.left + this.width - this.clear.right) / 2
  }

  get oy(): number {
    return (this.clear.top + this.height - this.clear.bottom) / 2
  }

  private get room(): { w: number; h: number; least: number } {
    const w = Math.max(80, this.width - this.clear.left - this.clear.right)
    const h = Math.max(80, this.height - this.clear.top - this.clear.bottom)
    return { w, h, least: Math.max(60, Math.min(w - 24, h - 36)) }
  }

  /** The camera from which the whole sky is seen. */
  get whole(): Camera {
    const areas = this.scene?.sky.areas ?? []
    if (areas.length === 0) return { x: 0, y: 0, s: 0.3 }
    const across = Math.max(...areas.map((area) => Math.abs(area.x))) + 330
    const top = Math.min(...areas.map((area) => area.y)) - 320
    const bottom = Math.max(...areas.map((area) => area.y)) + (this.phone ? 430 : 410)
    const { w, h } = this.room
    return { x: 0, y: (top + bottom) / 2, s: Math.min(w / (across * 2), h / (bottom - top)) }
  }

  get areaScale(): number {
    return this.room.least / AREA_SPAN
  }

  private fineOf(area: LifeArea): number {
    return this.scene?.sky.areas.find((one) => one.key === area)?.fine ?? 1
  }

  private closeScale(area: LifeArea): number {
    // On a small screen runes still need room between them; what does not fit is signposted.
    return Math.max(this.room.least, LEAST_CLOSE) / CONSTELLATION_SPAN / this.fineOf(area)
  }

  /** 0 to 1: how far the camera is from the whole sky towards one life area. */
  get nearness(): number {
    const far = this.whole.s
    return clamp(Math.log(this.camera.s / far) / Math.log(Math.max(1.01, this.areaScale / far)))
  }

  /** 0 to 1: how far the camera is from a life area towards one of its constellations. */
  detail(area: LifeArea): number {
    const from = this.areaScale
    return clamp(Math.log(this.camera.s / from) / Math.log(this.closeScale(area) / from))
  }

  sx(x: number): number {
    return (x - this.camera.x) * this.camera.s + this.ox
  }

  sy(y: number): number {
    return (y - this.camera.y) * this.camera.s + this.oy
  }

  /** The life area a point of the screen belongs to: the nearest one, so that all of the sky is somebody's (D-175). */
  areaAt(x: number, y: number): LifeArea | null {
    const px = (x - this.ox) / this.camera.s + this.camera.x
    const py = (y - this.oy) / this.camera.s + this.camera.y
    let best: LifeArea | null = null
    let least = Infinity
    for (const area of this.scene?.sky.areas ?? []) {
      const far = Math.hypot(area.x - px, area.y - py)
      if (far >= least) continue
      least = far
      best = area.key
    }
    return best
  }

  /** Whether a point of the screen is in the part no panel covers. */
  inSight(x: number, y: number, margin = 20): boolean {
    return (
      x > this.clear.left + margin &&
      x < this.width - this.clear.right - margin &&
      y > this.clear.top + margin &&
      y < this.height - this.clear.bottom - margin
    )
  }

  resize(width: number, height: number, clear: Clear) {
    if (
      width === this.width &&
      height === this.height &&
      clear.left === this.clear.left &&
      clear.top === this.clear.top &&
      clear.right === this.clear.right &&
      clear.bottom === this.clear.bottom &&
      this.camera.s > 0
    ) {
      return
    }
    // A view of the whole stays a view of the whole; a closer one keeps what it is close to.
    const all = this.camera.s <= 0 || this.camera.s <= this.whole.s * 1.03
    const share = this.camera.s / this.areaScale
    // When only a panel moved, nothing jumps. A new window is taken as it is, and before it
    // has once been drawn there is nothing to glide from.
    const glides = this.seen && width === this.width && height === this.height
    const covers =
      clear.left > this.clear.left ||
      clear.right > this.clear.right ||
      clear.top > this.clear.top ||
      clear.bottom > this.clear.bottom
    const middle = { x: this.ox, y: this.oy }
    const before = { ...this.camera }
    this.width = width
    this.height = height
    this.clear = clear
    if (glides) {
      // The middle of the view is elsewhere now, and what is on the screen stays where it is.
      this.camera.x += (this.ox - middle.x) / this.camera.s
      this.camera.y += (this.oy - middle.y) / this.camera.s
    }
    if (this.trip) {
      // On the way somewhere: the same place, as it now lies, in one movement.
      this.send(this.aim?.() ?? this.goal)
    } else if (all) {
      this.aim = () => this.whole
      this.send(this.whole, glides)
    } else if (covers || !glides) {
      this.aim = null
      this.send({ ...before, s: this.areaScale * share }, glides)
    }
    // A panel that went away uncovers more sky, which is no reason to move it.
    this.stale = true
  }

  /* --- Going places ------------------------------------------------------------ */

  private goal: Camera = { x: 0, y: 0, s: 1 }

  private send(to: Camera, smooth = true) {
    this.goal = to
    if (!smooth || !sane(this.camera)) {
      this.trip = null
      this.speed = AT_REST
      Object.assign(this.camera, to)
    } else {
      // A trip that takes over from another keeps the speed it finds, and lets it fade.
      const carry = this.trip ? { ...this.speed } : null
      this.trip = { path: flight(this.camera, to, this.room.least), share: 0, carry, age: 0 }
    }
    this.stale = true
  }

  /** Sets off for wherever `aim` says. False when there is no such place. */
  private head(aim: () => Camera | null): boolean {
    const to = aim()
    if (!to) return false
    this.aim = aim
    this.send(to)
    return true
  }

  private cameraFor(place: Place): Camera | null {
    const sky = this.scene?.sky
    if (!sky) return null
    if (place.level === 'universe') return this.whole
    if (place.level === 'area') {
      const area = sky.areas.find((one) => one.key === place.area)
      return area ? { x: area.x, y: area.y, s: this.areaScale } : null
    }
    const one = sky.constellations.find((item) => item.id === place.id)
    return one ? { x: one.x, y: one.y, s: this.scaleFor(one) } : null
  }

  private arrive(place: Place) {
    if (samePlace(place, this.place)) return
    this.place = place
    this.arrived(place, this.depth)
  }

  go(place: Place) {
    if (this.head(() => this.cameraFor(place))) this.arrive(place)
  }

  /** Back to a view it has been at before, exactly as it was. */
  goBack(camera: Camera, place: Place) {
    if (this.head(() => ({ ...camera }))) this.arrive(place)
  }

  private scaleFor(one: { r: number; area: LifeArea }): number {
    return Math.min(this.closeScale(one.area) * 1.15, this.room.least / (one.r * 2.56))
  }

  goToRune(rune: SkyRune) {
    // What it is connected to is chosen with it, so its neighbours get more room than usual.
    const from = this.camera.s
    this.head(() => {
      const close = this.closeScale(rune.area) * (this.phone ? 1.6 : 1.3)
      return { x: rune.x, y: rune.y, s: clamp(from, close, close * 1.5) }
    })
    this.arrive(
      rune.constellation
        ? { level: 'constellation', area: rune.area, id: rune.constellation }
        : { level: 'area', area: rune.area },
    )
  }

  /** Come far enough away to see all of these at once. */
  fit(runes: readonly SkyRune[]) {
    const first = runes[0]
    if (!first) return
    if (runes.length === 1) return this.goToRune(first)
    const xs = runes.map((rune) => rune.x)
    const ys = runes.map((rune) => rune.y)
    const left = Math.min(...xs)
    const right = Math.max(...xs)
    const top = Math.min(...ys)
    const bottom = Math.max(...ys)
    this.head(() => {
      const { w, h } = this.room
      const closest = Math.min(...runes.map((rune) => this.closeScale(rune.area))) * 1.1
      const s = Math.min((w - 170) / (right - left + 1), (h - 150) / (bottom - top + 1), closest)
      return { x: (left + right) / 2, y: (top + bottom) / 2, s: Math.max(s, this.whole.s) }
    })
  }

  /** One step back out. True when there was somewhere to go back to. */
  up(): boolean {
    if (this.place.level === 'universe') {
      if (this.camera.s <= this.whole.s * 1.03) return false
      this.go({ level: 'universe' })
    } else if (this.place.level === 'area') this.go({ level: 'universe' })
    else this.go({ level: 'area', area: this.place.area })
    return true
  }

  /** A hand on the sky ends whatever trip was under way. */
  private take() {
    this.trip = null
    this.aim = null
    this.speed = AT_REST
  }

  zoomBy(factor: number, x = this.ox, y = this.oy) {
    this.take()
    const areas = this.scene?.sky.areas ?? []
    const deepest = Math.max(1, ...areas.map((area) => this.closeScale(area.key))) * 2.6
    const s = clamp(this.camera.s * factor, this.whole.s * 0.7, deepest)
    const wx = (x - this.ox) / this.camera.s + this.camera.x
    const wy = (y - this.oy) / this.camera.s + this.camera.y
    this.camera.s = s
    this.camera.x = clamp(wx - (x - this.ox) / s, -EDGE, EDGE)
    this.camera.y = clamp(wy - (y - this.oy) / s, -EDGE, EDGE)
    this.stale = true
  }

  private pan(dx: number, dy: number) {
    this.take()
    this.camera.x = clamp(this.camera.x - dx / this.camera.s, -EDGE, EDGE)
    this.camera.y = clamp(this.camera.y - dy / this.camera.s, -EDGE, EDGE)
    this.stale = true
  }

  /** Works out where a pan or a zoom by hand has come to. */
  private sense() {
    const scene = this.scene
    if (!scene || scene.sky.areas.length === 0) return
    const { s, x, y } = this.camera
    const from = <T extends { x: number; y: number }>(list: readonly T[]): T | null =>
      list.reduce<T | null>(
        (best, one) => (!best || Math.hypot(one.x - x, one.y - y) < Math.hypot(best.x - x, best.y - y) ? one : best),
        null,
      )
    const area = from(scene.sky.areas)
    const close = area ? this.closeScale(area.key) : Infinity
    const depth = s < Math.sqrt(this.whole.s * this.areaScale) ? 0 : s < Math.sqrt(this.areaScale * close) ? 1 : 2
    const moved = depth !== this.depth
    this.depth = depth
    if (!this.trip) {
      let place: Place = { level: 'universe' }
      if (scene.selected) place = this.place
      else if (depth > 0 && area && Math.hypot(area.x - x, area.y - y) < AREA_RADIUS * 1.5) {
        place = { level: 'area', area: area.key }
        const one = depth === 2 ? from(scene.constellations.filter((item) => item.area === area.key)) : null
        if (one && Math.hypot(one.x - x, one.y - y) < one.r * 1.7) {
          place = { level: 'constellation', area: area.key, id: one.id }
        }
      }
      if (!samePlace(place, this.place)) {
        this.place = place
        this.arrived(place, depth)
        return
      }
    }
    if (moved) this.arrived(this.place, depth)
  }

  /* --- The clock ----------------------------------------------------------------- */

  show(scene: Scene, era: number) {
    this.scene = scene
    this.eraGoal = era
    if (this.camera.s <= 0) Object.assign(this.camera, this.whole)
    this.stale = true
  }

  private fly(trip: Trip, gap: number, still: boolean) {
    const before = { ...this.camera }
    trip.share = still ? 1 : Math.min(1, trip.share + gap / trip.path.duration)
    trip.age += gap
    const next = trip.path.at(trip.share)
    if (trip.carry && trip.share < 1 && trip.age < CARRY_MS) {
      // What it was doing is not dropped at once: that speed fades out over the new way.
      const fade = trip.age * (1 - trip.age / CARRY_MS) ** 2
      next.x += trip.carry.x * fade
      next.y += trip.carry.y * fade
      next.s *= Math.exp(trip.carry.z * fade)
    }
    Object.assign(this.camera, next)
    if (trip.share >= 1) {
      this.trip = null
      this.speed = AT_REST
    } else if (gap > 0) {
      this.speed = { x: (next.x - before.x) / gap, y: (next.y - before.y) / gap, z: Math.log(next.s / before.s) / gap }
    }
    this.stale = true
  }

  /** With no sky to draw on, everything is put in its place at once. */
  settle() {
    if (this.trip) this.send(this.goal, false)
    this.sense()
    this.placeElements()
  }

  step(now: number, still: boolean, dawn: Dawn | null = null): SkyView {
    const gap = clamp(now - this.last, 0, 60)
    this.last = now
    this.seen = true
    if (!sane(this.camera)) this.send(this.whole, false)
    if (this.trip) this.fly(this.trip, gap, still)
    this.era = still ? this.eraGoal : this.era + (this.eraGoal - this.era) * (1 - Math.exp(-gap / 420))
    this.sense()
    if (this.stale) {
      this.placeElements()
      this.stale = false
    }
    this.hold(now, dawn !== null)
    return this.painter.prepare(this, gap, still, dawn)
  }

  /**
   * While the sky comes into being, what is written over the runes and their lines waits
   * for them, and comes once they are all there (D-124).
   */
  private hold(now: number, dawning: boolean) {
    const names = this.frame?.classList
    if (!names) return
    if (dawning) {
      if (this.held === 'waiting') return
      names.remove('dawned')
      names.add('dawning')
      this.held = 'waiting'
    } else if (this.held === 'waiting') {
      names.remove('dawning')
      names.add('dawned')
      this.held = now
    } else if (this.held !== null && now - this.held > WORDS_MS) {
      names.remove('dawned')
      this.held = null
    }
  }

  paint(g: CanvasRenderingContext2D, seconds: number) {
    if (this.scene) this.painter.paint(g, this, this.scene, seconds)
  }

  get flying(): boolean {
    return this.trip !== null
  }

  /* --- The buttons over the drawing ------------------------------------------------ */

  /** Finds the map's buttons after React has put them there. */
  collect(root: HTMLElement) {
    if (root !== this.frame) {
      this.frame = root
      this.held = null
    }
    const before = this.elements
    this.elements = new Map()
    for (const element of root.querySelectorAll<HTMLElement>('[data-at]')) {
      const key = element.dataset.at ?? ''
      const kept = before.get(key)
      this.elements.set(key, kept?.element === element ? kept : { element, x: NaN, y: NaN })
    }
    this.stale = true
  }

  private put(key: string, x: number, y: number) {
    const placed = this.elements.get(key)
    if (!placed) return
    // Rounded to a tenth of a pixel, which is finer than anyone sees.
    const nx = Math.round(x * 10) / 10
    const ny = Math.round(y * 10) / 10
    if (placed.x === nx && placed.y === ny) return
    placed.x = nx
    placed.y = ny
    placed.element.style.transform = `translate(${nx}px, ${ny}px) translate(-50%, -50%)`
  }

  private span(key: string, size: number) {
    const element = this.elements.get(key)?.element
    if (!element) return
    const px = `${Math.round(size)}px`
    if (element.style.width !== px) element.style.width = element.style.height = px
  }

  private sizeOf(element: HTMLElement): { w: number; h: number } {
    let size = this.sizes.get(element)
    if (!size || size.w === 0) {
      size = { w: element.offsetWidth, h: element.offsetHeight }
      this.sizes.set(element, size)
    }
    return size
  }

  /** The words in a button changed, so it has to be measured again. */
  measure() {
    this.sizes = new WeakMap()
    this.stale = true
  }

  /** The bent line of a relationship on the screen. */
  bend(thread: Pick<Thread, 'from' | 'to'>, k?: number): Bend {
    const { from, to } = thread
    const x1 = this.sx(from.x)
    const y1 = this.sy(from.y)
    const x2 = this.sx(to.x)
    const y2 = this.sy(to.y)
    const curve = k ?? (from.constellation !== null && from.constellation === to.constellation ? 0.08 : 0.03)
    return [x1, y1, (x1 + x2) / 2 - (y2 - y1) * curve, (y1 + y2) / 2 + (x2 - x1) * curve, x2, y2]
  }

  private placeElements() {
    const scene = this.scene
    if (!scene) return
    this.taken = []
    this.kept = []
    for (const area of scene.sky.areas) {
      this.put(`area:${area.key}`, this.sx(area.x), this.sy(area.y))
      this.span(`area:${area.key}`, Math.max(64, AREA_RADIUS * 1.6 * this.camera.s))
    }
    for (const one of scene.constellations) {
      this.put(`constellation:${one.id}`, this.sx(one.x), this.sy(one.y))
      this.span(`constellation:${one.id}`, Math.max(44, one.r * 2.1 * this.camera.s))
    }
    for (const rune of scene.runes) this.put(`rune:${rune.id}`, this.sx(rune.x), this.sy(rune.y))
    for (const echo of scene.echoes) this.put(`echo:${echo.id}`, this.sx(echo.x), this.sy(echo.y))
    for (const { marker, runes } of scene.markers) {
      const [x, y] = this.markerSpot(runes)
      this.put(`marker:${marker.id}`, x, y)
    }
    for (const { route, steps } of scene.routes) {
      const middle = Math.floor((steps.length - 1) / 2)
      const a = steps[middle]
      const b = steps[middle + 1]
      if (!a || !b) continue
      const [x, y] = along(this.bend({ from: a, to: b }, 0.2), 0.5)
      this.put(`route:${route.id}`, x, y)
    }
    this.put('welcome', this.sx(0), this.sy(0))
    this.placeThreads(scene)
    this.placeWords()
  }

  /** Says what the pointer or the keyboard rests on now. */
  point(key: string | null) {
    if (key === this.hovered) return
    this.hovered = key
    for (const watcher of this.watchers) watcher()
  }

  /** Calls back each time something else is pointed at. */
  watch(watcher: () => void): () => void {
    this.watchers.add(watcher)
    return () => this.watchers.delete(watcher)
  }

  /** Puts the box of words by what it is now about. Its words are new, so it is measured. */
  tell(key: string) {
    this.told = key
    const words = this.elements.get(WORDS)?.element
    if (words) this.sizes.delete(words)
    this.placeWords()
  }

  /**
   * The words go under what they are about, or over it, and never behind a panel. For
   * something out of sight they stand at the edge it lies behind, and for a rune the sky
   * does not show at all, at the top.
   */
  private placeWords() {
    const words = this.elements.get(WORDS)?.element
    if (!words || this.told === null) return
    const about = this.elements.get(this.told)
    const { w, h } = this.sizeOf(words)
    const left = this.clear.left + 10
    const right = this.width - this.clear.right - 10
    const top = this.clear.top + 10
    const bottom = this.height - this.clear.bottom - 10
    if (!about) {
      if (this.told === this.hovered) this.put(WORDS, (left + right) / 2, top + h / 2)
      return
    }
    if (Number.isNaN(about.x)) return
    const away = this.sizeOf(about.element).h / 2 + 8
    const x = clamp(about.x - w / 2, left, Math.max(left, right - w))
    const y = about.y + away + h <= bottom ? about.y + away : about.y - away - h
    this.put(WORDS, x + w / 2, clamp(y, top, Math.max(top, bottom - h)) + h / 2)
  }

  /** A tension sits between what pulls apart; a blind spot sits beside the one rune it is about. */
  markerSpot(runes: readonly SkyRune[]): [number, number] {
    const [first, second] = runes
    if (!first) return [-999, -999]
    if (!second) {
      const out = glyphRadius(first, this.phone) * 1.55 + 9
      return [this.sx(first.x) + out * 0.75, this.sy(first.y) - out * 0.75]
    }
    // On the line that is drawn between them while it is open.
    if (runes.length === 2) return along(this.bend({ from: first, to: second }, TENSION_BEND), 0.5)
    const x = runes.reduce((sum, rune) => sum + this.sx(rune.x), 0) / runes.length
    const y = runes.reduce((sum, rune) => sum + this.sy(rune.y), 0) / runes.length
    return [x, y]
  }

  /** What each line says, somewhere along it, and signs for what lies out of sight. */
  private placeThreads(scene: Scene) {
    const selected = scene.selected
    if (!selected) return
    // Runes come first, with room for the name under each: nothing said about a line may cover one.
    for (const rune of scene.lit ? scene.runes.filter((one) => scene.lit?.has(one.id)) : []) {
      const r = glyphRadius(rune, this.phone) * (rune === selected ? 1.9 : 1.6)
      const x = this.sx(rune.x)
      const y = this.sy(rune.y)
      const rows = Math.ceil(rune.mark.name.length / 18)
      const wide = Math.min(18, rune.mark.name.length) * 9
      this.kept.push({ x: x - r, y: y - r, w: r * 2, h: r * 2 }, { x: x - wide / 2, y: y + r, w: wide, h: rows * (rune === selected ? 27 : 20) })
    }
    // A guess is given room first, because it has to carry its label.
    const threads = [...scene.threads].sort((a, b) => Number(b.guess) - Number(a.guess))
    for (const thread of threads) {
      const { line, other } = thread
      const chip = this.elements.get(`thread:${line.edgeId}`)?.element
      const sign = this.elements.get(`sign:${line.edgeId}`)?.element
      const anchored = scene.compared === null && (thread.from === selected || thread.to === selected)
      const seen = !thread.away && (!anchored || this.inSight(this.sx(other.x), this.sy(other.y), 14))
      if (chip) this.placeChip(chip, thread, seen)
      if (sign) this.placeSign(sign, selected, thread, seen)
    }
  }

  private covered(box: Box): boolean {
    return [...this.kept, ...this.taken].some((other) => overlaps(box, other))
  }

  private placeChip(chip: HTMLElement, thread: Thread, seen: boolean) {
    chip.classList.toggle('away', !seen)
    if (!seen) return
    const bend = this.bend(thread)
    const { w, h } = this.sizeOf(chip)
    let spot: Box | null = null
    for (const t of [0.5, 0.42, 0.58, 0.34, 0.66, 0.27, 0.73]) {
      const [x, y] = along(bend, t)
      const box = { x: x - w / 2, y: y - h / 2, w, h }
      if (this.covered(box)) continue
      spot = box
      break
    }
    // With no room its words are put away until it is pointed at. A guess never is.
    chip.classList.toggle('tucked', !spot && !thread.guess)
    const [x, y] = along(bend, 0.5)
    const box = spot ?? { x: x - w / 2, y: y - h / 2, w, h }
    this.put(`thread:${thread.line.edgeId}`, box.x + w / 2, box.y + h / 2)
    if (spot || thread.guess) this.taken.push(box)
  }

  private placeSign(sign: HTMLElement, selected: SkyRune, thread: Thread, seen: boolean) {
    sign.classList.toggle('away', seen)
    if (seen) return
    const { w, h } = this.sizeOf(sign)
    const left = this.clear.left + 10
    const right = this.width - this.clear.right - 10
    const top = this.clear.top + 10
    const bottom = this.height - this.clear.bottom - 10
    const px = this.sx(selected.x)
    const py = this.sy(selected.y)
    const dx = this.sx(thread.other.x) - px
    const dy = this.sy(thread.other.y) - py
    // Out towards where it is, as far as the edge or as the thing itself.
    const share = Math.min(
      1,
      dx === 0 ? 1 : ((dx > 0 ? right - 70 : left + 70) - px) / dx,
      dy === 0 ? 1 : ((dy > 0 ? bottom - 24 : top + 24) - py) / dy,
    )
    const box = {
      x: clamp(px + dx * share - w / 2, left, Math.max(left, right - w)),
      y: clamp(py + dy * share - h / 2, top, Math.max(top, bottom - h)),
      w,
      h,
    }
    // The nearest free place above or below it. With none it is left to the list beside the sky.
    const from = box.y
    let free = !this.covered(box)
    for (let i = 1; i < 24 && !free; i++) {
      box.y = from + Math.ceil(i / 2) * (i % 2 ? 1 : -1) * (h + 6)
      free = box.y >= top && box.y <= bottom - h && !this.covered(box)
    }
    sign.classList.toggle('away', !free)
    if (!free) return
    this.taken.push(box)
    sign.style.setProperty('--turn', `${Math.round((Math.atan2(dy, dx) * 180) / Math.PI)}deg`)
    this.put(`sign:${thread.line.edgeId}`, box.x + w / 2, box.y + h / 2)
  }

  /* --- Hands ------------------------------------------------------------------------ */

  /** Listens on the map's frame. Clicks stay with the buttons; this is for moving the sky. */
  listen(frame: HTMLElement): () => void {
    const at = (event: { clientX: number; clientY: number }) => {
      const box = frame.getBoundingClientRect()
      return { x: event.clientX - box.left, y: event.clientY - box.top }
    }
    const down = (event: PointerEvent) => {
      if (event.button !== 0 || (event.target as Element).closest('[data-still]')) return
      this.pointers.set(String(event.pointerId), at(event))
      this.dragged = this.pointers.size > 1
      this.travelled = this.dragged ? DRAG_PX + 1 : 0
      this.pinch = 0
    }
    const lift = (event: PointerEvent) => {
      this.pointers.delete(String(event.pointerId))
      if (this.pointers.size === 0) frame.classList.remove('dragging')
      if (event.pointerType !== 'mouse') this.point(null)
    }
    const move = (event: PointerEvent) => {
      const id = String(event.pointerId)
      // Let go of over a panel, where the frame does not hear it: nothing is being dragged.
      if (event.pointerType === 'mouse' && event.buttons === 0 && this.pointers.has(id)) lift(event)
      const before = this.pointers.get(id)
      if (!before) {
        const element = event.target as Element
        const target = element.closest<HTMLElement>('[data-at]')
        const { x, y } = at(event)
        // Between the parts of a life, the nearest one answers to the pointer.
        const near = target || element.closest('button, a, [data-still]') ? null : this.areaAt(x, y)
        this.point(event.pointerType === 'mouse' ? (target?.dataset.at ?? (near && `area:${near}`)) : null)
        return
      }
      const now = at(event)
      this.pointers.set(id, now)
      if (this.pointers.size === 2) {
        const [a, b] = [...this.pointers.values()]
        if (!a || !b) return
        const apart = Math.hypot(a.x - b.x, a.y - b.y)
        if (this.pinch > 0) this.zoomBy(apart / this.pinch, (a.x + b.x) / 2, (a.y + b.y) / 2)
        this.pinch = apart
        return
      }
      this.travelled += Math.abs(now.x - before.x) + Math.abs(now.y - before.y)
      if (this.travelled <= DRAG_PX) return
      if (!this.dragged) {
        this.dragged = true
        frame.setPointerCapture(event.pointerId)
        frame.classList.add('dragging')
      }
      this.pan(now.x - before.x, now.y - before.y)
    }
    const leave = () => this.point(null)
    const wheel = (event: WheelEvent) => {
      if ((event.target as Element).closest('[data-still]')) return
      event.preventDefault()
      const { x, y } = at(event)
      const lines = event.deltaMode ? 20 : 1
      this.zoomBy(Math.exp(-event.deltaY * (event.ctrlKey ? 0.01 : 0.0016) * lines), x, y)
    }
    frame.addEventListener('pointerdown', down)
    frame.addEventListener('pointermove', move)
    frame.addEventListener('pointerup', lift)
    frame.addEventListener('pointercancel', lift)
    frame.addEventListener('pointerleave', leave)
    frame.addEventListener('wheel', wheel, { passive: false })
    return () => {
      frame.removeEventListener('pointerdown', down)
      frame.removeEventListener('pointermove', move)
      frame.removeEventListener('pointerup', lift)
      frame.removeEventListener('pointercancel', lift)
      frame.removeEventListener('pointerleave', leave)
      frame.removeEventListener('wheel', wheel)
    }
  }

  /** Whether the click that has just come only ended a drag. Asked once for each click. */
  endedDrag(): boolean {
    const was = this.dragged
    this.dragged = false
    return was
  }

  /** The constellation the view is in, when it is close enough to be in one. */
  get current(): ShownConstellation | null {
    const place = this.place
    if (place.level !== 'constellation') return null
    return this.scene?.constellations.find((one) => one.id === place.id) ?? null
  }
}
