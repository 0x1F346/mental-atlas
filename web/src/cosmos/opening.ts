// The first moments (D-124, D-127). The sky is not simply there when the app opens: it
// comes into being, slowly and in an order. First nothing, then the far galaxies, the far
// stars from the middle outwards, the parts of the life together, and last the runes.
// One clock runs through all of it, and it only moves on while frames are being drawn.
import { LIFE_AREAS } from '../api/generated/vocabulary'
import { clamp } from './maths'

/** When each part begins and how long it takes, in milliseconds. */
export const OPENING = {
  /** Nothing at all, while the page finds its feet. */
  dark: 400,
  /** The far galaxies fade in, each in its own turn. */
  far: { at: 400, spread: 700, each: 1100 },
  /** The far stars, from the middle outwards. */
  stars: { at: 1150, spread: 1000, each: 500 },
  /**
   * The parts of the life, in one wave (D-127): the middle and the fullest of the others
   * lead it together, and each of the rest comes a little after the last.
   */
  areas: { at: 2400, gap: 90, each: 1250 },
  /** The page over the sky: its bar and its panels. */
  page: { at: 2400, each: 1500, quick: 450, settle: 900 },
  /** The runes, once the atlas is there to show them. */
  runes: { at: 3500, spread: 1950, each: 480, beat: 350 },
} as const

/** The first frames set the sky up and may take long. Nothing is counted until they are done. */
const WARMING = 3
/** A frame that took longer than this slows the opening down, and never skips part of it. */
const LONGEST_FRAME = 80
/** How much faster it all goes once the owner has pressed something. */
const HURRY = 6

/** How far the sky has come into being, for whoever draws it. Every share is 0 to 1. */
export interface Dawn {
  /** The far gas. */
  haze: number
  /** A far galaxy. `turn`, 0 to 1, is how early its own turn is. */
  far: (turn: number) => number
  /** A far star, by how far from the middle it is: 0 there, 1 at the farthest corner. */
  star: (distance: number) => number
  /** Each part of the life, in the order the sky was given them. */
  areas: readonly number[]
  /** Milliseconds since the runes began to come. Null before they have. */
  runes: number | null
}

export interface Lit {
  glow: number
  x: number
  y: number
  /** How much is in it, where that is known. The fullest comes first. */
  weight?: number
}

export class Opening {
  /** Milliseconds of the sky's part that have been shown. */
  private sky = 0
  private runes: number | null = null
  private warming = WARMING
  private pace = 1
  /** Which turn each part of the life has in their wave. */
  private turns: number[] | null = null

  /** One frame on. `atlas` says whether there is anything to show runes with. */
  step(gap: number, atlas: boolean) {
    if (this.warming > 0) {
      this.warming -= 1
      return
    }
    const by = clamp(gap, 0, LONGEST_FRAME) * this.pace
    const whole = this.skyOver
    this.sky = Math.min(SKY_MS, this.sky + by)
    if (this.runes !== null) this.runes += by
    else if (atlas && this.sky >= OPENING.runes.at) {
      // Arriving at the atlas later, the runes wait a moment for the sky to light up, and
      // a press from before, on another page, does not hurry them.
      this.runes = whole ? -OPENING.runes.beat : 0
      if (whole) this.pace = 1
    }
  }

  /** The owner pressed something: what is still coming comes quickly, and none of it is left out. */
  hurry() {
    if (!this.skyOver || this.runes !== null) this.pace = HURRY
  }

  get hurried(): boolean {
    return this.pace > 1
  }

  /** Still in the dark at the start, where a slow machine can be noticed unseen. */
  get dark(): boolean {
    return this.sky < OPENING.dark
  }

  get counting(): boolean {
    return this.warming === 0
  }

  /** The page's own things may begin to show. */
  get pageDue(): boolean {
    return this.sky >= OPENING.page.at
  }

  /** The sky itself is all there. The runes may still be to come. */
  get skyOver(): boolean {
    return this.sky >= SKY_MS
  }

  get over(): boolean {
    return this.skyOver && this.runes !== null && this.runes >= RUNES_MS
  }

  dawn(areas: readonly Lit[]): Dawn {
    const { far, stars } = OPENING
    const { at, gap, each } = OPENING.areas
    const sky = this.sky
    // The order is settled when the first of them is due: by then the atlas has said what is known.
    if (!this.turns || this.turns.length !== areas.length || sky < at) this.turns = turnsOf(areas)
    return {
      haze: clamp((sky - far.at) / (stars.at + stars.spread + stars.each - far.at)),
      far: (turn) => clamp((sky - far.at - turn * far.spread) / far.each),
      star: (distance) => clamp((sky - stars.at - clamp(distance) * stars.spread) / stars.each),
      areas: this.turns.map((turn) => clamp((sky - at - turn * gap) / each)),
      runes: this.runes,
    }
  }
}

/** The sky's own part is over when the last part of the life is there. */
const SKY_MS = Math.max(
  OPENING.areas.at + (LIFE_AREAS.length - 2) * OPENING.areas.gap + OPENING.areas.each,
  OPENING.page.at + OPENING.page.each,
)
const RUNES_MS = OPENING.runes.spread + OPENING.runes.each

/** How long the runes take to go out once everything has been deleted (D-180). */
export const DUSK_MS = 3600

/**
 * The runes going out again, in the reverse of the order they came in: the last to come is
 * the first to go, and the owner's own star is the last. The universe behind them stays.
 * It is over when they are gone, and holds them so until the atlas has none to draw.
 */
export class Dusk {
  private gone = 0

  step(gap: number) {
    this.gone = Math.min(DUSK_MS, this.gone + clamp(gap, 0, LONGEST_FRAME))
  }

  get over(): boolean {
    return this.gone >= DUSK_MS
  }

  dawn(areas: number): Dawn {
    return {
      haze: 1,
      far: () => 1,
      star: () => 1,
      areas: Array.from({ length: areas }, () => 1),
      runes: RUNES_MS * (1 - this.gone / DUSK_MS),
    }
  }
}

/** The whole of it, when the atlas is what is opened. */
export const OPENING_MS = OPENING.runes.at + RUNES_MS

/**
 * The parts of the life come in one wave (D-127). The middle is not ahead of the others: it
 * comes with the fullest of them, and each of the rest a turn after the one before.
 */
export function turnsOf(areas: readonly Lit[]): number[] {
  const middle = areas.findIndex((area) => area.x === 0 && area.y === 0)
  const much = (area: Lit) => area.weight ?? area.glow
  const around = areas
    .map((area, index) => ({ area, index }))
    .filter(({ index }) => index !== middle)
    .sort((a, b) => much(b.area) - much(a.area) || a.index - b.index)
  const turns = areas.map(() => 0)
  around.forEach(({ index }, turn) => (turns[index] = turn))
  return turns
}
