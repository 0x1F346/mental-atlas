import { expect, test } from 'vitest'

import type { LifeArea } from '../api/generated/vocabulary'
import { areasFor } from '../cosmos/areas'
import { birthTimes } from './birth'
import type { SkyConstellation, SkyMap, SkyRune } from './layout'
import { mark } from './testMap'

const AREAS = areasFor(false).map((look) => ({ ...look, name: look.key, light: 0.5, fine: 1 }))
const middleOf = (area: LifeArea) => AREAS.find((one) => one.key === area) ?? { x: 0, y: 0 }

/** A rune `away` from the middle of its area. */
function rune(id: string, area: LifeArea, away: number, constellation: string | null = null, self = false): SkyRune {
  const middle = middleOf(area)
  return { id, mark: mark(id, { life_area: area, is_self: self }), area, constellation, x: middle.x + away, y: middle.y }
}

function group(id: string, area: LifeArea, size: number, away: number): { one: SkyConstellation; runes: SkyRune[] } {
  const runes = Array.from({ length: size }, (_, index) => rune(`${id}.${index}`, area, away + index * 10, id))
  const middle = middleOf(area)
  const one = { id, area, name: id, plainName: id, ownerName: null, note: null, memberIds: runes.map((each) => each.id), theme: null, x: middle.x + away, y: middle.y, r: 60 }
  return { one, runes }
}

function skyOf(runes: SkyRune[], constellations: SkyConstellation[] = []): SkyMap {
  return { areas: AREAS, runes: new Map(runes.map((one) => [one.id, one])), echoes: [], constellations }
}

const SPAN = 2000

test('the owner’s own star comes first, then its part of the life, then the others, the fullest first', () => {
  const runes = [
    rune('me', 'self', 0, null, true),
    rune('self.a', 'self', 40),
    ...Array.from({ length: 3 }, (_, index) => rune(`love.${index}`, 'love', 30 + index)),
    ...Array.from({ length: 9 }, (_, index) => rune(`family.${index}`, 'family', 30 + index)),
    ...Array.from({ length: 5 }, (_, index) => rune(`work.${index}`, 'work', 30 + index)),
  ]
  const times = birthTimes(skyOf(runes), SPAN)
  expect(times.size).toBe(runes.length)
  expect(times.get('me')).toBe(0)
  const firstOf = (area: LifeArea) => Math.min(...runes.filter((one) => one.area === area && one.id !== 'me').map((one) => times.get(one.id) ?? 0))
  const order: LifeArea[] = ['self', 'family', 'work', 'love']
  const starts = order.map(firstOf)
  expect(starts).toEqual([...starts].sort((a, b) => a - b))
  expect(new Set(starts).size).toBe(4)
  // After the owner's own star there is a breath before anything else.
  expect(starts[0]).toBeGreaterThan(30)
  // One after the other: each part is well under way before the next begins.
  for (const [index, start] of starts.entries()) if (index > 0) expect(start - (starts[index - 1] ?? 0)).toBeGreaterThan(SPAN / 8)
})

test('in a part the constellations come by size, those of one size together, and what belongs to none comes after, from the middle out', () => {
  const big = group('big', 'family', 7, 200)
  const twins = [group('twin-a', 'family', 4, -150), group('twin-b', 'family', 4, 90)]
  const small = group('small', 'family', 2, 30)
  const loose = [rune('far', 'family', 260), rune('near', 'family', 12), rune('between', 'family', -120)]
  const all = [big, ...twins, small]
  const times = birthTimes(
    skyOf(
      [...loose, ...all.flatMap((one) => one.runes)],
      all.map((each) => each.one),
    ),
    SPAN,
  )
  const startOf = (one: { runes: SkyRune[] }) => Math.min(...one.runes.map((each) => times.get(each.id) ?? 0))
  const endOf = (one: { runes: SkyRune[] }) => Math.max(...one.runes.map((each) => times.get(each.id) ?? 0))
  expect(startOf(big)).toBe(0)
  expect(startOf(twins[0] as (typeof twins)[0])).toBeGreaterThan(startOf(big))
  expect(startOf(twins[0] as (typeof twins)[0])).toBe(startOf(twins[1] as (typeof twins)[1]))
  expect(startOf(small)).toBeGreaterThan(startOf(twins[0] as (typeof twins)[0]))
  // The stars of one constellation come almost together, from its middle.
  for (const one of all) expect(endOf(one) - startOf(one)).toBeLessThanOrEqual(140)
  expect(times.get('big.0')).toBeLessThan(times.get('big.6') ?? 0)
  // What belongs to no constellation follows all of them, the nearest to the middle first.
  const last = Math.max(...all.map(endOf))
  const [near, between, far] = ['near', 'between', 'far'].map((id) => times.get(id) ?? 0)
  expect(near).toBeGreaterThan(last)
  expect(between).toBeGreaterThan(near as number)
  expect(far).toBeGreaterThan(between as number)
})

test('however much there is, the last rune is not later than the time there is', () => {
  const kinds: LifeArea[] = ['self', 'family', 'work', 'love', 'friendships', 'body_health']
  const groups = kinds.flatMap((area, index) => Array.from({ length: 4 + index }, (_, which) => group(`${area}.${which}`, area, 3 + which, which * 40)))
  const loose = kinds.flatMap((area, index) => Array.from({ length: 30 + index * 9 }, (_, which) => rune(`${area}.loose.${which}`, area, which * 3)))
  const runes = [rune('me', 'self', 0, null, true), ...loose, ...groups.flatMap((one) => one.runes)]
  const times = birthTimes(
    skyOf(
      runes,
      groups.map((each) => each.one),
    ),
    SPAN,
  )
  expect(times.size).toBe(runes.length)
  expect(Math.min(...times.values())).toBe(0)
  expect(Math.max(...times.values())).toBeLessThanOrEqual(SPAN)
  expect(Math.max(...times.values())).toBeGreaterThan(SPAN * 0.9)
  // An empty sky has nothing to wait for.
  expect(birthTimes(skyOf([]), SPAN).size).toBe(0)
})
