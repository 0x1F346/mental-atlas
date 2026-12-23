// One canvas behind the whole app, and one clock. The atlas drives it while it is open;
// every other page sits over the same sky, dimmed and left where it was.
import { AREA_RADIUS, areasFor } from './areas'
import { clamp } from './maths'
import { Void, type SkyView } from './void'

/** Something that decides what the sky shows and draws its own things over it. */
export interface Painter {
  /** Moves on to `now` (milliseconds) and says what the background is to show. */
  step: (now: number, still: boolean) => SkyView
  /** Drawn over the background. `seconds` stands still under reduced motion. */
  paint: (g: CanvasRenderingContext2D, seconds: number) => void
}

/** How lit the sky is behind a page of writing. */
const RESTING = 0.3
/** Behind a page the sky only drifts, so it is drawn less often. */
const RESTING_MS = 45
const STILL_MS = 120

export class SkyEngine {
  private canvas: HTMLCanvasElement | null = null
  private g: CanvasRenderingContext2D | null = null
  private background: Void | null = null
  private painter: Painter | null = null
  private view: SkyView | null = null
  private request = 0
  private last = 0
  private drawn = 0
  /** A running average of the time between frames, to notice a machine that cannot keep up. */
  private slow = 0
  private sharp = 2
  private dim = 0
  private started = 0
  private asleep = false

  mount(canvas: HTMLCanvasElement): () => void {
    this.canvas = canvas
    this.g = canvas.getContext('2d')
    if (!this.g) return () => undefined
    this.background ??= new Void()
    this.resize()
    const resize = () => this.resize()
    window.addEventListener('resize', resize)
    this.request = requestAnimationFrame(this.frame)
    return () => {
      window.removeEventListener('resize', resize)
      cancelAnimationFrame(this.request)
      this.canvas = null
      this.g = null
    }
  }

  /** The atlas takes the sky while it is open, and gives it back when it closes. */
  attach(painter: Painter): () => void {
    this.painter = painter
    return () => {
      if (this.painter === painter) this.painter = null
    }
  }

  get drawing(): boolean {
    return this.g !== null
  }

  /** Nothing is drawn until the sky is woken again: for a screen that is meant to be still. */
  sleep(): () => void {
    this.asleep = true
    if (this.canvas) this.canvas.style.visibility = 'hidden'
    return () => {
      this.asleep = false
      if (this.canvas) this.canvas.style.visibility = ''
    }
  }

  /** Bring the next shooting star forward. */
  wish() {
    this.background?.wish()
  }

  private resize() {
    const { canvas, g } = this
    if (!canvas || !g) return
    const ratio = Math.min(window.devicePixelRatio || 1, this.sharp)
    canvas.width = Math.max(1, Math.round(window.innerWidth * ratio))
    canvas.height = Math.max(1, Math.round(window.innerHeight * ratio))
    g.setTransform(ratio, 0, 0, ratio, 0, 0)
    this.drawn = 0
  }

  private readonly frame = (now: number) => {
    this.request = requestAnimationFrame(this.frame)
    const { g, background } = this
    const width = window.innerWidth
    const height = window.innerHeight
    if (this.asleep || !g || !background || width < 40 || height < 40) return
    const still = prefersStill()
    const wait = still ? STILL_MS : this.painter ? 0 : RESTING_MS
    if (now - this.drawn < wait) return
    this.drawn = now
    const gap = now - this.last
    this.last = now
    if (this.painter && !still && gap < 400) {
      this.slow = this.slow * 0.95 + gap * 0.05
      if (this.slow > 30 && background.lighter()) this.slow = 0
      else if (this.slow > 38 && this.sharp > 1) {
        this.sharp = 1
        this.slow = 0
        this.resize()
      }
    }
    if (!this.started) this.started = now
    // The clock of the stars. Held at one moment, nothing moves.
    const seconds = still ? 0 : (now - this.started) / 1000

    const view = this.painter ? this.painter.step(now, still) : this.resting(width, height)
    const goal = this.painter ? view.dim : RESTING
    this.dim = still ? goal : this.dim + (goal - this.dim) * clamp(gap / 260, 0.02, 0.4)
    this.view = view
    background.draw(g, { ...view, dim: this.dim }, seconds, still)
    if (this.painter) {
      g.globalAlpha = 1
      this.painter.paint(g, seconds)
      g.globalAlpha = 1
      g.globalCompositeOperation = 'source-over'
    }
  }

  /** The sky as it was last seen, or the whole of it before the atlas has been opened. */
  private resting(width: number, height: number): SkyView {
    if (this.view) {
      return { ...this.view, width, height, ox: width / 2, oy: height / 2, near: 1, deep: Math.min(this.view.deep, 0.4) }
    }
    const areas = areasFor(height > width * 1.1)
    const across = Math.max(...areas.map((area) => Math.abs(area.x))) + AREA_RADIUS
    const down = Math.max(...areas.map((area) => Math.abs(area.y))) + AREA_RADIUS
    const whole = Math.max(width / (across * 2), height / (down * 2))
    return {
      width,
      height,
      ox: width / 2,
      oy: height / 2,
      camera: { x: 0, y: 0, s: whole },
      whole,
      dim: RESTING,
      near: 1,
      deep: 0,
      areas: areas.map((area) => ({ ...area, glow: 0.5, warm: 0 })),
    }
  }
}

export function prefersStill(): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}
