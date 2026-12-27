// One canvas behind the whole app, and one clock. The atlas drives it while it is open;
// every other page sits over the same sky, dimmed and left where it was.
import { AREA_RADIUS, areasFor } from './areas'
import { clamp } from './maths'
import { Dusk, OPENING, Opening, type Dawn } from './opening'
import { grainOver } from './texture'
import { Void, type SkyView } from './void'

/** Something that decides what the sky shows and draws its own things over it. */
export interface Painter {
  /**
   * Moves on to `now` (milliseconds) and says what the background is to show. `dawn` is how
   * far the sky has come into being, while it still is.
   */
  step: (now: number, still: boolean, dawn: Dawn | null) => SkyView
  /** Drawn over the background. `seconds` stands still under reduced motion. */
  paint: (g: CanvasRenderingContext2D, seconds: number) => void
}

/** How lit the sky is behind a page of writing. */
const RESTING = 0.3
/** Behind a page the sky only drifts, so it is drawn less often. */
const RESTING_MS = 45
const STILL_MS = 120
/** Told to the page, so that its bar and panels come in with the sky and not before it. */
type PageState = 'dark' | 'rising' | 'settling'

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
  /** The first moments (D-124). Null once all of it has come, and where nothing is to move. */
  private opening: Opening | null = null
  /** The runes going out, once everything has been deleted (D-180). */
  private dusk: { of: Dusk; told: () => void } | null = null
  private page: { state: PageState; since: number; quick: boolean } | null = null
  /** How long the frames in the dark took, to settle how finely to draw before anything shows. */
  private readonly probe = { total: 0, frames: 0 }

  mount(canvas: HTMLCanvasElement): () => void {
    this.canvas = canvas
    this.g = canvas.getContext('2d')
    if (!this.g) return () => undefined
    if (!this.background) {
      this.background = new Void()
      // It opens once: when the app does.
      if (!prefersStill() && !this.asleep) {
        this.opening = new Opening()
        this.page = { state: 'dark', since: 0, quick: false }
        // The names in the sky are written with these. Asked for now, they are there in time.
        for (const font of ['25px Marcellus', "13px 'Figtree Variable'"]) void document.fonts?.load?.(font)?.catch(() => undefined)
      }
    }
    this.tellPage()
    this.resize()
    const resize = () => this.resize()
    const hurry = () => this.opening?.hurry()
    window.addEventListener('resize', resize)
    for (const press of PRESSES) window.addEventListener(press, hurry, { capture: true, passive: true })
    this.request = requestAnimationFrame(this.frame)
    return () => {
      window.removeEventListener('resize', resize)
      for (const press of PRESSES) window.removeEventListener(press, hurry, { capture: true })
      cancelAnimationFrame(this.request)
      delete document.documentElement.dataset.opening
      this.wake()
      this.canvas = null
      this.g = null
    }
  }

  /** Whether the sky is still coming into being. */
  get opens(): boolean {
    return this.opening !== null
  }

  private tellPage() {
    const root = document.documentElement
    if (!this.page) delete root.dataset.opening
    else root.dataset.opening = this.page.quick && this.page.state === 'rising' ? 'rising quick' : this.page.state
  }

  /** The page's own things come in once the sky is under way, and then its glass clears. */
  private turnPage(now: number) {
    const { page, opening } = this
    if (!page) return
    const { each, quick, settle } = OPENING.page
    const before = page.state
    if (page.state === 'dark' && (!opening || opening.pageDue)) {
      Object.assign(page, { state: 'rising', since: now, quick: opening?.hurried ?? true })
    } else if (page.state === 'rising' && now - page.since >= (page.quick ? quick : each)) {
      Object.assign(page, { state: 'settling', since: now })
    } else if (page.state === 'settling' && now - page.since >= settle) {
      this.page = null
    }
    if (this.page?.state !== before) this.tellPage()
  }

  /** Nothing waits for an opening that is not going to be seen. */
  private endOpening() {
    this.opening = null
    this.page = null
    this.tellPage()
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
    this.wake()
    this.endOpening()
    if (this.canvas) this.canvas.style.visibility = 'hidden'
    return () => {
      this.asleep = false
      if (this.canvas) this.canvas.style.visibility = ''
    }
  }

  /**
   * Lets the runes go out, and says when they are gone. They stay out until `wake`, so that
   * the atlas can be read again in between without any of them coming back for a moment.
   * Where nothing is drawn or nothing is to move, there is nothing to wait for.
   */
  fade(): Promise<void> {
    if (!this.g || this.asleep || prefersStill() || !this.painter) return Promise.resolve()
    this.endOpening()
    this.dusk?.told()
    return new Promise((told) => {
      this.dusk = { of: new Dusk(), told }
    })
  }

  wake() {
    this.dusk?.told()
    this.dusk = null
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
    if (still && this.opening) this.endOpening()
    this.turnPage(now)
    const opening = this.opening
    const coming = opening !== null && !opening.skyOver
    const wait = still ? STILL_MS : this.painter || coming ? 0 : RESTING_MS
    if (now - this.drawn < wait) return
    this.drawn = now
    const gap = now - this.last
    this.last = now
    if (opening?.dark) this.weigh(gap, opening)
    else if (this.painter && !still && gap < 400) {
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

    opening?.step(gap, this.painter !== null)
    // Which part of the life comes when is read from the sky as it was a frame ago.
    const dawn = opening?.dawn(this.view?.areas ?? []) ?? null
    this.dusk?.of.step(gap)
    if (this.dusk?.of.over || (this.dusk && still)) this.dusk.told()
    // The background is all there while the runes go out, so only the atlas is told of it.
    const shown = dawn ?? this.dusk?.of.dawn(this.view?.areas.length ?? 0) ?? null
    const view = this.painter ? this.painter.step(now, still, shown) : this.resting(width, height)
    const goal = this.painter ? view.dim : RESTING
    // In the dark there is nothing to ease from: the light is where it will be.
    this.dim = still || opening?.dark ? goal : this.dim + (goal - this.dim) * clamp(gap / 260, 0.02, 0.4)
    this.view = view
    background.draw(g, dawn ? { ...view, dim: this.dim, dawn } : { ...view, dim: this.dim }, seconds, still)
    if (opening?.over) this.opening = null
    if (this.painter) {
      g.globalAlpha = 1
      this.painter.paint(g, seconds)
      g.globalAlpha = 1
      g.globalCompositeOperation = 'source-over'
    }
    grainOver(g, width, height, seconds, still)
  }

  /**
   * The frames drawn in the dark say how fast this machine is. What has to be drawn more
   * coarsely is settled there, where nobody sees it change.
   */
  private weigh(gap: number, opening: Opening) {
    if (!opening.counting || gap <= 0 || gap > 400) return
    this.probe.total += gap
    this.probe.frames += 1
    const usual = this.probe.total / this.probe.frames
    if (this.probe.frames < 4 || usual <= 30) return
    this.background?.lighter()
    if (usual > 38 && this.sharp > 1) {
      this.sharp = 1
      this.resize()
    }
    this.probe.total = this.probe.frames = 0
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

/** What the owner does to say: I am here, go on. */
const PRESSES = ['pointerdown', 'keydown', 'wheel'] as const

export function prefersStill(): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}
