// Draws the atlas over the living background: stars that become carved runes as you come
// close, the lines of the constellations, and names that keep out of each other's way.
import { GLYPHS } from '../cosmos/glyphs'
import { arrive, clamp, ease, mix, pale, rgba, seedOf, TAU, type Colour } from '../cosmos/maths'
import { OPENING, type Dawn } from '../cosmos/opening'
import { flare, type SkyView } from '../cosmos/void'
import type { LifeArea, NodeType } from '../api/generated/vocabulary'
import { birthTimes } from './birth'
import type { SkyMap, SkyRune } from './layout'
import { glyphRadius, massOf, type Scene, type ShownConstellation } from './scene'
import { along, overlaps, TENSION_BEND, type Box, type MapView } from './view'

const TITLE_FONT = "Marcellus, 'Iowan Old Style', Georgia, serif"
const TEXT_FONT = "'Figtree Variable', Figtree, sans-serif"
const INK: Colour = [241, 238, 251]
const SOFT: Colour = [201, 194, 226]
const CLASH: Colour = [255, 156, 138]
const GUESS = 'Hypothesis'
/** A rune that is coming into being starts this share of the way in towards the middle of its area. */
const RUNE_DRIFT = 0.1

interface Label {
  text: string
  /** A second, smaller line: that this is a hypothesis. */
  tag?: string
  x: number
  y: number
  size: number
  /** Higher is placed first. */
  rank: number
  alpha: number
  colour: Colour
  /** How far from the point it may be moved to find room. */
  gap?: number
  /** Drawn even where it has to touch another name. */
  must?: boolean
  one?: boolean
  /** A constellation's own sign, drawn before its name. */
  sign?: boolean
}

/** The sign of a constellation: a few stars joined into a figure, as `icons.tsx` draws it. */
const SIGN_STARS: [number, number, number][] = [
  [-0.42, 0.26, 0.09],
  [-0.15, -0.22, 0.11],
  [0.18, -0.04, 0.09],
  [0.42, -0.4, 0.08],
  [0.3, 0.38, 0.08],
]
const SIGN_LINES: [number, number][] = [
  [0, 1],
  [1, 2],
  [2, 3],
  [2, 4],
]

function drawSign(g: CanvasRenderingContext2D, x: number, y: number, size: number, colour: string) {
  g.save()
  g.strokeStyle = colour
  g.fillStyle = colour
  g.lineWidth = Math.max(1, size * 0.06)
  g.globalAlpha = 0.65
  g.beginPath()
  for (const [from, to] of SIGN_LINES) {
    const a = SIGN_STARS[from]
    const b = SIGN_STARS[to]
    if (!a || !b) continue
    g.moveTo(x + a[0] * size, y + a[1] * size)
    g.lineTo(x + b[0] * size, y + b[1] * size)
  }
  g.stroke()
  g.globalAlpha = 1
  for (const [dx, dy, r] of SIGN_STARS) {
    g.beginPath()
    g.arc(x + dx * size, y + dy * size, r * size, 0, Math.PI * 2)
    g.fill()
  }
  g.restore()
}

/** Break a name into rows of about this many letters, at its spaces. */
export function rowsOf(text: string, most = 18): string[] {
  if (text.length <= most) return [text]
  const rows: string[] = []
  for (const word of text.split(' ')) {
    const last = rows.at(-1)
    if (last !== undefined && `${last} ${word}`.length <= most) rows[rows.length - 1] = `${last} ${word}`
    else rows.push(word)
  }
  if (rows.length <= 3) return rows
  return [rows[0] ?? '', rows[1] ?? '', `${rows[2] ?? ''}…`]
}

/**
 * What is written under a rune. A hypothesis always says so where its name is
 * (.claude/rules/web.md), and never only by how it is drawn.
 */
export function nameOf(rune: Pick<SkyRune, 'mark'>): { text: string; tag?: string } {
  return rune.mark.is_hypothesis ? { text: rune.mark.name, tag: GUESS } : { text: rune.mark.name }
}

export function nameOfConstellation(one: Pick<ShownConstellation, 'label' | 'guess'>): { text: string; tag?: string } {
  return one.guess ? { text: one.label, tag: GUESS } : { text: one.label }
}

/** 0 to 1: how much is seen of what waits for its part of life to be gone into (D-154). */
export function arrival(nearness: number): number {
  return ease(clamp((nearness - 0.35) / 0.5))
}

/** Follows a value over time, at the same pace whatever the frame rate. */
function follow(now: number, goal: number, gap: number, pace: number): number {
  return now + (goal - now) * (1 - Math.exp(-gap / pace))
}

/** How soon what is pointed at has lit up, and how soon it has faded again (D-156). */
const TOUCH_IN_MS = 90
const TOUCH_OUT_MS = 190
/**
 * How strongly the owner's own star is drawn, and how strongly while it is pointed at. Its
 * rays lie over each other and burn out to white, so this is less than the light that is
 * seen: with its reach it comes to about 30% less than at full strength, measured.
 */
const SELF_LIGHT = 0.4
const SELF_TOUCHED = 0.6
const SELF_REACH = 0.8

/**
 * The owner's own star, drawn the way the pole star is: a bright heart, four long rays
 * up, down and to the sides, and four short ones between them (D-140).
 */
function polaris(g: CanvasRenderingContext2D, x: number, y: number, reach: number, colour: Colour) {
  g.save()
  g.translate(x, y)
  g.globalCompositeOperation = 'lighter'
  const halo = g.createRadialGradient(0, 0, 0, 0, 0, reach * 0.55)
  halo.addColorStop(0, 'rgba(255,255,255,.95)')
  halo.addColorStop(0.18, rgba(pale(colour, 0.75), 0.7))
  halo.addColorStop(1, rgba(colour, 0))
  g.fillStyle = halo
  g.beginPath()
  g.arc(0, 0, reach * 0.55, 0, TAU)
  g.fill()
  for (let ray = 0; ray < 8; ray++) {
    const long = ray % 2 === 0
    const length = reach * (long ? 1 : 0.46)
    const half = reach * (long ? 0.055 : 0.04)
    g.save()
    g.rotate((ray * TAU) / 8)
    const light = g.createLinearGradient(0, 0, length, 0)
    light.addColorStop(0, 'rgba(255,255,255,.95)')
    light.addColorStop(0.35, rgba(pale(colour, 0.8), long ? 0.75 : 0.5))
    light.addColorStop(1, rgba(pale(colour, 0.6), 0))
    g.fillStyle = light
    g.beginPath()
    g.moveTo(0, -half)
    g.lineTo(length, 0)
    g.lineTo(0, half)
    g.closePath()
    g.fill()
    g.restore()
  }
  g.restore()
}

export class SkyPainter {
  /** 0 to 1 for every rune ever seen: how present it is, eased as chapters and filters change. */
  private readonly presence = new Map<string, number>()
  private readonly glow = new Map<LifeArea, number>()
  private readonly warm = new Map<LifeArea, number>()
  /** 0 to 1 for whatever is pointed at, or was a moment ago: how far it has lit up. */
  private readonly touch = new Map<string, number>()
  private readonly flares = new Map<LifeArea, HTMLCanvasElement>()
  private readonly marks = new Map<NodeType, Path2D>()
  private readonly widths = new Map<string, number>()
  private hush = 1
  private apart = 0
  private labels: Label[] = []
  /** Where the carved runes are, so that no name is written across one. */
  private solid: Box[] = []
  /** While the sky is coming into being (D-124): how far it is, and when each rune is due. */
  private dawn: Dawn | null = null
  private births: { of: SkyMap; at: Map<string, number>; counts: Map<LifeArea, number> } | null = null

  /** 0 to 1: how far a rune has come into being. 1 for all of them once the opening is over. */
  private born(rune: SkyRune): number {
    const { dawn } = this
    if (!dawn) return 1
    if (dawn.runes === null) return 0
    return clamp((dawn.runes - (this.births?.at.get(rune.id) ?? 0)) / OPENING.runes.each)
  }

  /** 0 to 1: how much of a rune is there to be seen, for all but its light. */
  private shown(view: MapView, scene: Scene, rune: SkyRune): number {
    return (this.presence.get(rune.id) ?? 0) * ease(this.born(rune)) * (scene.held.has(rune.id) ? arrival(view.nearness) : 1)
  }

  private touched(key: string): number {
    return this.touch.get(key) ?? 0
  }

  private easeTouch(hovered: string | null, step: number) {
    if (hovered !== null && !this.touch.has(hovered)) this.touch.set(hovered, 0)
    for (const [key, now] of this.touch) {
      const on = key === hovered
      const next = follow(now, on ? 1 : 0, step, on ? TOUCH_IN_MS : TOUCH_OUT_MS)
      if (!on && next < 0.01) this.touch.delete(key)
      else this.touch.set(key, next)
    }
  }

  /** Moves what eases on by `gap` milliseconds and says what the background is to show. */
  prepare(view: MapView, gap: number, still: boolean, dawn: Dawn | null = null): SkyView {
    const scene = view.scene
    const step = still ? 1e9 : gap
    this.easeTouch(view.hovered, step)
    this.dawn = still ? null : dawn
    if (!this.dawn) this.births = null
    else if (scene && this.births?.of !== scene.sky) {
      const counts = new Map<LifeArea, number>()
      for (const rune of scene.sky.runes.values()) counts.set(rune.area, (counts.get(rune.area) ?? 0) + 1)
      this.births = { of: scene.sky, at: birthTimes(scene.sky, OPENING.runes.spread), counts }
    }
    const deep = Math.max(0, ...(scene?.sky.areas.map((area) => this.nearest(view, area.key)) ?? []))
    const set = scene?.lit && (scene.selected || scene.route || scene.derivedId || scene.compared) ? 1 : 0
    this.apart = follow(this.apart, set, step, 220)
    this.hush = follow(this.hush, mix(1, 0.62, set) * mix(1, 0.55, deep), step, 260)
    if (scene) {
      for (const rune of scene.sky.runes.values()) {
        const goal = scene.byId.has(rune.id) ? 1 : 0
        const now = this.presence.get(rune.id)
        // What is there when the atlas opens comes in its turn, and not all at once.
        const first = still || this.dawn ? goal : 0
        this.presence.set(rune.id, now === undefined ? first : follow(now, goal, step, 340))
      }
    }
    const areas = (scene?.sky.areas ?? []).map((area) => {
      const light = scene?.light.get(area.key) ?? area.light
      const pointed = view.hovered === `area:${area.key}` ? 1 : 0
      const glow = follow(this.glow.get(area.key) ?? light, clamp(light * 1.05, 0.05, 1), step, 520)
      const warm = follow(this.warm.get(area.key) ?? 0, pointed, step, 260)
      this.glow.set(area.key, glow)
      this.warm.set(area.key, warm)
      const lit = { x: area.x, y: area.y, colour: area.colour, second: area.second, glow, warm }
      // The galaxies follow in the order their runes will.
      return this.births ? { ...lit, weight: this.births.counts.get(area.key) ?? 0 } : lit
    })
    return {
      width: view.width,
      height: view.height,
      ox: view.ox,
      oy: view.oy,
      camera: view.camera,
      whole: view.whole.s,
      dim: 1,
      near: this.hush,
      deep,
      shift: view.era * 260,
      areas,
    }
  }

  private nearest(view: MapView, area: LifeArea): number {
    const place = view.place
    return place.level !== 'universe' && place.area === area ? view.detail(area) : 0
  }

  paint(g: CanvasRenderingContext2D, view: MapView, scene: Scene, seconds: number) {
    const { nearness } = view
    const shown = (rune: SkyRune) => this.shown(view, scene, rune)
    const colours = new Map(scene.sky.areas.map((area) => [area.key, area.colour]))
    const colourOf = (area: LifeArea): Colour => colours.get(area) ?? INK
    const details = new Map(scene.sky.areas.map((area) => [area.key, view.detail(area.key)]))
    const current = view.current
    const { lit } = scene
    const apart = this.apart
    this.labels = []
    this.solid = []
    g.globalCompositeOperation = 'lighter'
    g.lineCap = 'round'

    // The constellations' own lines.
    for (const one of scene.constellations) {
      const detail = details.get(one.area) ?? 0
      const touch = this.touched(`constellation:${one.id}`)
      const near = current?.id === one.id ? 0.75 : mix(0.2, 0.75, touch)
      const base = mix(mix(0.3, 0.55, nearness), near, detail) * mix(1, 1.3, touch) * mix(1, 0.28, apart) * one.strength
      g.strokeStyle = rgba(pale(colourOf(one.area), 0.35), 1)
      g.lineWidth = mix(0.7, 1.2, detail)
      for (const { a, b, guess } of one.lines) {
        const x1 = view.sx(a.x)
        const y1 = view.sy(a.y)
        const x2 = view.sx(b.x)
        const y2 = view.sy(b.y)
        if (off(view, Math.min(x1, x2), Math.max(x1, x2), Math.min(y1, y2), Math.max(y1, y2))) continue
        g.globalAlpha = clamp(base * Math.min(shown(a), shown(b)))
        g.setLineDash(guess && nearness > 0.5 ? [3, 6] : [])
        g.beginPath()
        g.moveTo(x1, y1)
        g.lineTo(x2, y2)
        g.stroke()
      }
    }
    g.setLineDash([])

    this.paintRoutes(g, view, scene, colourOf)
    this.paintThreads(g, view, scene, colourOf)

    // A concept that lives in a second area: a small ring there, tied to its own star.
    for (const echo of scene.echoes) {
      const home = scene.byId.get(echo.of.id)
      if (!home) continue
      const x = view.sx(echo.x)
      const y = view.sy(echo.y)
      const chosen = scene.selected?.id === home.id
      const here = this.touched(`echo:${echo.id}`)
      const lift = chosen ? 1 : Math.max(here, this.touched(`rune:${home.id}`))
      // What is over is as faint here as at home (D-145).
      const standing = mix(scene.strength.get(home.id) ?? 1, 1, lift)
      const alpha = mix(lit && !lit.has(home.id) ? 0.2 : mix(0.4, 0.8, details.get(echo.area) ?? 0), 1, here) * shown(home) * standing
      if (lift > 0) {
        g.globalAlpha = 0.4 * lift * shown(home)
        g.strokeStyle = rgba(pale(colourOf(home.area), 0.4), 1)
        g.lineWidth = 1
        g.setLineDash([2, 6])
        g.beginPath()
        g.moveTo(view.sx(home.x), view.sy(home.y))
        g.lineTo(x, y)
        g.stroke()
        g.setLineDash([])
      }
      if (off(view, x - 12, x + 12, y - 12, y + 12)) continue
      g.globalAlpha = alpha
      g.strokeStyle = rgba(pale(colourOf(home.area), 0.4), 1)
      g.lineWidth = mix(1.2, 2.2, here)
      g.beginPath()
      g.arc(x, y, mix(2.6, 6, details.get(echo.area) ?? 0) * mix(1, 1.3, here), 0, TAU)
      g.stroke()
      if (chosen || (details.get(echo.area) ?? 0) > 0.75) {
        this.say({ ...nameOf(home), x, y: y + 10, size: 13, rank: chosen ? 45 : 6, alpha: (chosen ? 1 : 0.6) * (1 - here), colour: SOFT, gap: 10 })
      }
    }

    for (const rune of scene.sky.runes.values()) this.paintRune(g, view, scene, rune, details, colourOf, seconds)
    g.globalCompositeOperation = 'source-over'
    g.globalAlpha = 1

    // Names of places, by how far away they are.
    const calm = mix(1, 0.28, apart)
    for (const [index, area] of scene.sky.areas.entries()) {
      if (scene.welcoming && area.x === 0 && area.y === 0) continue
      // A place has its name once it is there.
      const far = (1 - ease(clamp((nearness - 0.45) / 0.4))) * ease(this.dawn ? (this.dawn.areas[index] ?? 0) : 1)
      this.say({
        text: area.name,
        x: view.sx(area.x),
        y: view.sy(area.y + (view.phone ? 285 : 308)),
        // On a phone with the sheet up the whole sky is small, and so are its names.
        size: view.phone ? clamp(view.whole.s * 95, 12, 17) : 25,
        rank: 60,
        alpha: far * calm * mix(0.6, 1, clamp((this.glow.get(area.key) ?? 0) * 1.6)),
        colour: pale(area.colour, 0.65),
        must: true,
        one: true,
      })
    }
    for (const one of scene.constellations) {
      const detail = details.get(one.area) ?? 0
      const touch = detail < 0.4 ? this.touched(`constellation:${one.id}`) : 0
      const seen = ease(clamp((nearness - 0.5) / 0.4)) * (1 - ease(clamp((detail - 0.35) / 0.3)))
      const alpha = Math.max(seen, touch)
      if (alpha < 0.03) continue
      const low = Math.max(...one.shown.map((rune) => rune.y))
      const mine = view.place.level !== 'universe' && view.place.area === one.area
      this.say({
        ...nameOfConstellation(one),
        x: view.sx(one.x),
        y: view.sy(low) + 14,
        size: view.phone ? 15 : one.shown.length > 5 ? 19 : 16,
        rank: 50 + Math.min(9, one.shown.length / 4),
        alpha: alpha * (mine ? 1 : mix(0.4, 1, touch)) * mix(mix(0.4, 1, one.strength), 1, touch) * calm * Math.max(...one.shown.map(shown)),
        colour: pale(colourOf(one.area), 0.7),
        must: true,
        sign: true,
      })
    }
    this.write(g, view)
  }

  private paintRune(
    g: CanvasRenderingContext2D,
    view: MapView,
    scene: Scene,
    rune: SkyRune,
    details: ReadonlyMap<LifeArea, number>,
    colourOf: (area: LifeArea) => Colour,
    seconds: number,
  ) {
    const birth = this.born(rune)
    const presence = this.shown(view, scene, rune)
    if (presence < 0.02) return
    // Coming into being, it moves a little way out from the middle of its area.
    const middle = birth < 1 ? scene.sky.areas.find((area) => area.key === rune.area) : undefined
    const out = middle ? 1 - RUNE_DRIFT * (1 - arrive(birth)) : 1
    const x = view.sx(middle ? middle.x + (rune.x - middle.x) * out : rune.x)
    const y = view.sy(middle ? middle.y + (rune.y - middle.y) * out : rune.y)
    if (off(view, x - 90, x + 90, y - 90, y + 90)) return
    const { lit } = scene
    const { phone, nearness } = view
    const detail = details.get(rune.area) ?? 0
    const colour = colourOf(rune.area)
    const mass = massOf(rune)
    const chosen = rune === scene.selected || rune === scene.compared
    // What is pointed at lights up, and fades again when it is left.
    const touch = this.touched(`rune:${rune.id}`)
    const beat = seedOf(rune.id) % 628 / 100
    const among = lit ? lit.has(rune.id) : true
    const close = view.place.level !== 'constellation' || view.place.id === rune.constellation
    const beside = Math.max(touch, this.touched(`constellation:${rune.constellation}`))
    // Out of the light: another constellation when close, anything unlit when some are lit.
    const share = among
      ? mix(close || lit ? 1 : mix(1, 0.4, detail), 1, beside)
      : mix(mix(1, 0.2, scene.lit ? Math.max(this.apart, 0.75) : 0), 1, touch)
    const age = (scene.fade.get(rune.id) ?? 0) * 0.35
    const faint = scene.faint.has(rune.id)
    // What is over steps back until it is pointed at or chosen (D-145).
    const standing = chosen ? 1 : mix(scene.strength.get(rune.id) ?? 1, 1, touch)
    const alpha = presence * share * Math.min(faint ? 0.6 : 1, standing)

    // Close enough to read, it stops being a star and becomes a rune.
    const single = scene.lit && among && this.apart > 0.5 && !view.flying
    const glyph = Math.max(ease(clamp((detail - 0.35) / 0.35)), single ? this.apart : 0)
    const shimmer = 0.92 + 0.1 * Math.sin(seconds * 0.8 + beat) + 0.07 * Math.sin(seconds * 1.9 + beat * 3)
    const size =
      mix(mix(6.2, 8.2, nearness), 13, detail) *
      (0.45 + mass * 0.36) *
      shimmer *
      (phone ? mix(0.66, 1, nearness) : mix(0.88, 1, nearness)) *
      (chosen ? 1.35 : mix(lit && among && !scene.selected ? 1.25 : 1, 1.4, touch)) *
      // It swells as it lights, and settles.
      (birth < 1 ? mix(0.4, 1, arrive(birth)) * (1 + 0.55 * Math.sin(Math.PI * birth)) : 1)
    g.globalCompositeOperation = 'lighter'
    const own = rune.mark.is_self ? mix(SELF_LIGHT, SELF_TOUCHED, touch) : 1
    g.globalAlpha = clamp(alpha * (1 - age) * mix(1, 0.5, glyph) * own)
    g.drawImage(this.flareOf(rune.area, colour), x - size * 1.6, y - size * 1.6, size * 3.2, size * 3.2)
    if (rune.mark.is_self) {
      const reach = Math.max(phone ? 22 : 30, mix(size * 4.4, glyphRadius(rune, phone) * 5, glyph)) * SELF_REACH * (chosen ? 1.15 : mix(1, 1.1, touch))
      g.globalAlpha = clamp(alpha) * own
      polaris(g, x, y, reach * (1 + 0.05 * Math.sin(seconds * 0.9)), colour)
    }

    if (glyph > 0.02) {
      const q = glyphRadius(rune, phone) * (chosen ? 1.2 : mix(1, 1.14, touch))
      const ring = q * 1.55
      const strength = glyph * alpha
      if (glyph > 0.5 && alpha > 0.25) this.solid.push({ x: x - ring, y: y - ring, w: ring * 2, h: ring * 2 })
      g.globalCompositeOperation = 'source-over'
      // The owner's own star stays a star, the one the rest is found by (D-140).
      if (!rune.mark.is_self) {
      if (touch > 0) {
        // Its colour spills out around it, so that it is plain which of many is pointed at.
        g.globalCompositeOperation = 'lighter'
        g.globalAlpha = strength * touch
        g.drawImage(this.flareOf(rune.area, colour), x - ring * 2.7, y - ring * 2.7, ring * 5.4, ring * 5.4)
        g.globalCompositeOperation = 'source-over'
      }
      g.globalAlpha = strength
      g.fillStyle = 'rgba(9,7,22,.86)'
      g.beginPath()
      g.arc(x, y, ring, 0, TAU)
      g.fill()
      if (touch > 0) {
        g.fillStyle = rgba(colour, 0.24 * touch)
        g.fill()
      }
      g.strokeStyle = rgba(pale(colour, 0.55 * touch), mix(faint ? 0.4 : 0.85, 1, touch))
      g.lineWidth = Math.max(chosen ? 2 : 1.2, 2.6 * touch)
      g.setLineDash(rune.mark.is_hypothesis ? [3, 5] : [])
      g.stroke()
      g.setLineDash([])
      if (rune.mark.status === 'observed') {
        g.globalAlpha = strength * 0.6
        g.beginPath()
        g.arc(x, y, ring + 4, 0, TAU)
        g.stroke()
        g.globalAlpha = strength
      }
      // One bead for each chapter it lives in, when it is more than one.
      const chapters = rune.mark.chapters
      if (chapters.length > 1) {
        g.fillStyle = rgba(pale(colour, 0.6), 1)
        const far = ring + (rune.mark.status === 'observed' ? 8 : 4.5)
        chapters.forEach((_, index) => {
          const angle = -TAU / 4 + (index - (chapters.length - 1) / 2) * (11 / far)
          g.beginPath()
          g.arc(x + Math.cos(angle) * far, y + Math.sin(angle) * far, 2.1, 0, TAU)
          g.fill()
        })
      }
      g.save()
      g.translate(x, y)
      g.scale(q / 10.5, q / 10.5)
      g.shadowColor = rgba(colour, 1)
      g.shadowBlur = chosen ? 22 : mix(9, 26, touch)
      g.fillStyle = rgba(pale(colour, mix(0.5, 0.9, touch)), mix(1 - age * 0.6, 1, touch))
      g.fill(this.markOf(rune.mark.type))
      g.restore()
      }
      this.say({
        ...nameOf(rune),
        x,
        y: y + ring + 5,
        size: chosen ? 19 : phone ? 14 : 16,
        rank: 10 + Math.min(20, rune.mark.evidence_count) + (among && close ? 20 : 0) + (chosen ? 50 : 0) - (rune.mark.over ? 15 : 0),
        // The box that comes for what is pointed at says the name too (D-157).
        alpha: strength * (chosen ? 1 : 1 - touch),
        colour: INK,
        gap: ring + 5,
        must: Boolean(chosen || (lit && among && lit.size < 12)),
      })
    } else if (lit && among) {
      this.say({ ...nameOf(rune), x, y: y + 14, size: 16, rank: 40 + mass, alpha: alpha * (1 - touch), colour: INK, gap: 14 })
    }
  }

  private paintRoutes(g: CanvasRenderingContext2D, view: MapView, scene: Scene, colourOf: (area: LifeArea) => Colour) {
    for (const shown of scene.routes) {
      const open = shown === scene.route
      const touch = this.touched(`route:${shown.route.id}`)
      // From far away a pattern is not drawn: it would be one more line among many.
      const strength = open ? 1 : mix(0.2, 0.7, touch) * ease(clamp((view.nearness - 0.5) / 0.4)) * mix(1, 0.2, this.apart)
      if (strength < 0.02) continue
      shown.steps.slice(1).forEach((to, index) => {
        const from = shown.steps[index]
        if (!from) return
        const bend = view.bend({ from, to }, 0.2)
        this.line(g, bend, colourOf(from.area), colourOf(to.area), strength * this.both(from, to), {
          arrow: open || touch > 0.3,
          guess: shown.route.is_hypothesis,
        })
      })
    }
    // What pulls apart, while its card is open or it is pointed at.
    for (const { marker, runes } of scene.markers) {
      const [from, to] = runes
      if (marker.kind !== 'tension' || !from || !to) continue
      const strength = marker.id === scene.derivedId ? 1 : 0.7 * this.touched(`marker:${marker.id}`)
      if (strength) {
        this.line(g, view.bend({ from, to }, TENSION_BEND), CLASH, CLASH, strength * this.both(from, to), { guess: marker.is_hypothesis })
      }
    }
  }

  private paintThreads(g: CanvasRenderingContext2D, view: MapView, scene: Scene, colourOf: (area: LifeArea) => Colour) {
    for (const thread of scene.threads) {
      const active = thread.line.edgeId === scene.selectedEdgeId
      const touch = Math.max(this.touched(`thread:${thread.line.edgeId}`), this.touched(`sign:${thread.line.edgeId}`))
      const quiet = scene.selectedEdgeId !== null && !active
      const from = thread.clash ? CLASH : colourOf(thread.from.area)
      const to = thread.clash ? CLASH : colourOf(thread.to.area)
      this.line(g, view.bend(thread), from, to, (thread.away ? 0.4 : quiet ? 0.35 : 1) * this.both(thread.from, thread.to), {
        guess: thread.guess,
        away: thread.away !== null,
        wide: active ? 1 : touch,
        // Which way it reads: towards the rune it is said of.
        end: glyphRadius(thread.to, view.phone) * (thread.to === scene.selected ? 1.86 : 1.55) + 7,
      })
    }
  }

  /** A line is there once both its ends are. */
  private both(a: SkyRune, b: SkyRune): number {
    return this.dawn ? ease(Math.min(this.born(a), this.born(b))) : 1
  }

  private line(
    g: CanvasRenderingContext2D,
    bend: ReturnType<MapView['bend']>,
    from: Colour,
    to: Colour,
    alpha: number,
    how: { guess?: boolean; arrow?: boolean; away?: boolean; wide?: number; end?: number } = {},
  ) {
    const [x1, y1, cx, cy, x2, y2] = bend
    const blend = g.createLinearGradient(x1, y1, x2, y2)
    blend.addColorStop(0, rgba(pale(from, 0.3), 1))
    blend.addColorStop(1, rgba(pale(to, 0.3), 1))
    g.strokeStyle = blend
    const wide = how.wide ?? 0
    for (const [width, share] of [
      [mix(7, 11, wide), mix(0.13, 0.2, wide)],
      [mix(1.6, 2.2, wide), 0.9],
    ] as const) {
      g.globalAlpha = alpha * share
      g.lineWidth = width
      g.setLineDash(width < 3 ? (how.away ? [1, 8] : how.guess ? [3, 7] : []) : [])
      g.beginPath()
      g.moveTo(x1, y1)
      g.quadraticCurveTo(cx, cy, x2, y2)
      g.stroke()
    }
    g.setLineDash([])
    const length = Math.hypot(x2 - x1, y2 - y1)
    if (how.arrow || (how.end && length > how.end * 2.2)) {
      // In the middle of a pattern's step, or at the edge of the rune the line runs to.
      const t = how.end ? 1 - how.end / length : 0.5
      const [x, y] = along(bend, t)
      const [bx, by] = along(bend, t - 0.02)
      g.save()
      g.translate(x, y)
      g.rotate(Math.atan2(y - by, x - bx))
      g.globalAlpha = alpha
      g.fillStyle = rgba(pale(to, 0.6), 1)
      g.beginPath()
      g.moveTo(8, 0)
      g.lineTo(-5, -5)
      g.lineTo(-2, 0)
      g.lineTo(-5, 5)
      g.fill()
      g.restore()
    }
    g.globalAlpha = 1
  }

  private flareOf(area: LifeArea, colour: Colour): HTMLCanvasElement {
    let image = this.flares.get(area)
    if (!image) this.flares.set(area, (image = flare(colour)))
    return image
  }

  private markOf(type: NodeType): Path2D {
    let path = this.marks.get(type)
    if (!path) this.marks.set(type, (path = new Path2D(GLYPHS[type])))
    return path
  }

  private say(label: Label) {
    if (label.alpha > 0.03) this.labels.push(label)
  }

  private wide(g: CanvasRenderingContext2D, font: string, text: string): number {
    const key = `${font}|${text}`
    let width = this.widths.get(key)
    if (width === undefined) {
      g.font = font
      width = g.measureText(text).width
      // Measured before the fonts are in, it would be wrong for good.
      if (document.fonts?.status !== 'loading') this.widths.set(key, width)
    }
    return width
  }

  /** Puts the names down, the most important first, each where there is still room for it. */
  private write(g: CanvasRenderingContext2D, view: MapView) {
    const used: Box[] = [...view.taken, ...this.solid]
    g.textAlign = 'center'
    g.lineJoin = 'round'
    for (const label of this.labels.sort((a, b) => b.rank - a.rank)) {
      const font = `${label.size}px ${TITLE_FONT}`
      const small = Math.max(11, label.size * 0.68)
      const tagFont = `${small}px ${TEXT_FONT}`
      const rows = label.one ? [label.text] : rowsOf(label.text)
      const high = label.size * 1.12
      // A sign stands before the first row and takes its room there.
      const signed = label.sign ? label.size * 1.25 : 0
      const width = Math.max(
        ...rows.map((row, index) => this.wide(g, font, row) + (index === 0 ? signed : 0)),
        label.tag ? this.wide(g, tagFont, label.tag) : 0,
      )
      const height = rows.length * high + (label.tag ? small * 1.25 : 0)
      const { x, y, gap } = label
      const spots: [number, number][] = [[x, y]]
      if (gap) {
        spots.push(
          [x, y - gap * 2 - height],
          [x + gap + width / 2 + 6, y - gap - height / 2],
          [x - gap - width / 2 - 6, y - gap - height / 2],
        )
      }
      const boxAt = ([bx, by]: [number, number]): Box => ({ x: bx - width / 2 - 4, y: by, w: width + 8, h: height + 2 })
      const inside = (box: Box) => box.x > view.clear.left && box.x + box.w < view.width - view.clear.right
      let spot = spots.find((one) => inside(boxAt(one)) && !used.some((other) => overlaps(boxAt(one), other, 0)))
      if (!spot) {
        if (!label.must) continue
        spot = spots[0] as [number, number]
      }
      used.push(boxAt(spot))
      const [sx, sy] = spot
      g.lineWidth = 4
      g.strokeStyle = `rgba(5,4,13,${label.alpha * 0.75})`
      g.fillStyle = rgba(label.colour, label.alpha)
      g.font = font
      rows.forEach((row, index) => {
        const line = sy + label.size * 0.86 + index * high
        const shift = index === 0 ? signed / 2 : 0
        g.strokeText(row, sx + shift, line)
        g.fillText(row, sx + shift, line)
        if (index === 0 && signed) {
          const left = sx + shift - this.wide(g, font, row) / 2 - signed / 2
          drawSign(g, left, line - label.size * 0.32, label.size, rgba(label.colour, label.alpha))
        }
      })
      if (label.tag) {
        g.font = tagFont
        g.fillStyle = rgba(SOFT, label.alpha)
        const line = sy + rows.length * high + small * 0.9
        g.strokeText(label.tag, sx, line)
        g.fillText(label.tag, sx, line)
      }
    }
  }
}

function off(view: MapView, left: number, right: number, top: number, bottom: number): boolean {
  return right < 0 || left > view.width || bottom < 0 || top > view.height
}
