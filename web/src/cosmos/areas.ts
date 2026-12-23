// The six life areas as the sky shows them: where each lies and the two colours of its gas.
import { LIFE_AREAS, type LifeArea } from '../api/generated/vocabulary'
import { rgba, TAU, type Colour } from './maths'

export interface AreaLook {
  key: LifeArea
  /** The area's own colour. In the sky, colour says where in a life a thing belongs. */
  colour: Colour
  /** The colour its gas turns to at the edges. */
  second: Colour
  x: number
  y: number
}

const LOOKS: Record<LifeArea, [Colour, Colour]> = {
  self: [[183, 148, 255], [255, 122, 200]],
  love: [[255, 122, 168], [255, 170, 120]],
  family: [[255, 196, 107], [255, 120, 90]],
  friendships: [[95, 224, 200], [90, 150, 230]],
  work: [[111, 168, 255], [150, 110, 255]],
  body_health: [[255, 138, 100], [240, 90, 150]],
}

/** How far across one area's gas is, from its middle, in the sky's own units. */
export const AREA_RADIUS = 400

/** Self is the centre; the others lie around it in the order of the vocabulary, clockwise. */
const AROUND = LIFE_AREAS.filter((area) => area !== 'self')

/** The six areas. On a screen taller than it is wide the ring is stood on its end. */
export function areasFor(tall: boolean): AreaLook[] {
  return LIFE_AREAS.map((key) => {
    const [colour, second] = LOOKS[key]
    const place = AROUND.indexOf(key as (typeof AROUND)[number])
    if (place < 0) return { key, colour, second, x: 0, y: 0 }
    const angle = -TAU / 4 + TAU / AROUND.length / 2 + (TAU / AROUND.length) * place
    return {
      key,
      colour,
      second,
      x: Math.cos(angle) * (tall ? 760 : 1180),
      y: Math.sin(angle) * (tall ? 1300 : 880),
    }
  })
}

export function areaColour(area: LifeArea): Colour {
  return LOOKS[area][0]
}

export function areaCss(area: LifeArea, alpha = 1): string {
  return rgba(LOOKS[area][0], alpha)
}
