import { expect, test } from 'vitest'

import { AREA_RADIUS } from '../cosmos/areas'
import { figure, gather } from './constellations'
import { layoutSky } from './layout'
import { arrival } from './paint'
import { buildScene } from './scene'
import { link, mapOf, mark, propsOf, ring } from './testMap'
import type { Territory } from './types'

const THEME: Territory = {
  id: 't1',
  name: 'Being on call',
  life_area: 'work',
  colour: 0,
  status: 'hypothesis',
  status_line: 'Hypothesis: nobody has said this directly.',
  is_hypothesis: true,
  member_ids: ['a', 'b', 'far'],
  polygon: [],
  anchor: [0, 0],
}

test('a theme is a constellation of its members in its own part of life', () => {
  const map = mapOf([mark('a'), mark('b'), mark('far', { life_area: 'family' })], [], { territories: [THEME] })
  const { constellations, loose } = gather(map)
  expect(constellations).toEqual([
    expect.objectContaining({ id: 't1', name: 'Being on call', plainName: 'Around a', memberIds: ['a', 'b'], theme: THEME }),
  ])
  expect(loose).toEqual(['far'])
})

test('what no theme holds gathers around the rune most of it is connected to', () => {
  const { marks, links } = ring('r', 5)
  const { constellations, loose } = gather(mapOf([...marks, mark('alone')], links))
  expect(constellations).toHaveLength(1)
  expect(constellations[0]).toMatchObject({ id: 'around:r0', name: 'Around r0', theme: null })
  expect(new Set(constellations[0]?.memberIds)).toEqual(new Set(marks.map((one) => one.id)))
  expect(loose).toEqual(['alone'])
})

test('two connected runes are not yet a constellation, and the owner is never in one', () => {
  const me = mark('me', { type: 'person', is_self: true, life_area: 'self' })
  const map = mapOf([me, mark('a'), mark('b')], [link('a', 'b'), link('me', 'a'), link('me', 'b')])
  expect(gather(map).constellations).toEqual([])
})

test('a crowd is split into constellations small enough to take in', () => {
  const { marks, links } = ring('r', 60)
  const { constellations } = gather(mapOf(marks, links))
  expect(Math.max(...constellations.map((one) => one.memberIds.length))).toBeLessThanOrEqual(14)
})

test('a figure holds a constellation together with as few lines as it takes', () => {
  const at = (id: string) => ({ a: { x: 0, y: 0 }, b: { x: 1, y: 0 }, c: { x: 9, y: 0 } })[id]
  const lines = figure(['a', 'b', 'c'], [link('a', 'c'), link('b', 'c'), link('a', 'b'), link('c', 'elsewhere')], at)
  // The long way from a to c is left out: b already joins them.
  expect(lines.map((one) => one.id)).toEqual(['a>b', 'b>c'])
})

const crowd = () => {
  const areas = ['work', 'family', 'self'] as const
  const parts = areas.flatMap((life_area) => [1, 2, 3, 4].map((n) => ring(`${life_area}${n}-`, 13, { life_area })))
  const extra = Array.from({ length: 40 }, (_, index) => mark(`x${index}`, { life_area: 'work' }))
  return mapOf(
    [mark('me', { is_self: true, life_area: 'self' }), ...parts.flatMap((part) => part.marks), ...extra],
    parts.flatMap((part) => part.links),
  )
}

test('two hundred runes each have a place of their own, inside the light of their part of life', () => {
  const sky = layoutSky(crowd(), false)
  expect(sky.runes.size).toBe(1 + 12 * 13 + 40)
  const runes = [...sky.runes.values()]
  for (const [index, one] of runes.entries()) {
    const area = sky.areas.find((item) => item.key === one.area)
    if (!area) throw new Error('no area')
    expect(Math.hypot(one.x - area.x, one.y - area.y)).toBeLessThanOrEqual(AREA_RADIUS)
    for (const other of runes.slice(index + 1)) {
      if (other.area !== one.area) continue
      // Things shrink together when it is crowded, so nearness is measured against that.
      expect(Math.hypot(one.x - other.x, one.y - other.y) / area.fine, `${one.id} and ${other.id}`).toBeGreaterThan(9)
    }
  }
  expect(sky.runes.get('me')).toMatchObject({ x: 0, y: 0 })
})

test('the same map is always laid out the same, and hiding a rune moves nothing', () => {
  const one = layoutSky(crowd(), false)
  const again = layoutSky(crowd(), false)
  expect([...again.runes.values()].map(({ id, x, y }) => [id, x, y])).toEqual(
    [...one.runes.values()].map(({ id, x, y }) => [id, x, y]),
  )
  const { marks, links } = ring('r', 5)
  const map = mapOf(marks, links)
  const all = buildScene(propsOf(map), false)
  const some = buildScene(propsOf(map, { hiddenIds: new Set(['r1', 'r2']) }), false)
  expect(some.runes.map((rune) => rune.id)).toEqual(['r0', 'r3', 'r4'])
  for (const rune of some.runes) expect(rune).toBe(all.byId.get(rune.id))
  expect(some.constellations[0]?.shown).toHaveLength(3)
  // Lines are only drawn between runes that are there.
  expect(some.constellations[0]?.lines).toHaveLength(2)
})

test('a line into another chapter is kept, and points at where its other end would be', () => {
  const map = mapOf([mark('a'), mark('b', { life_area: 'family' })], [link('a', 'b')])
  const lines = [{ edgeId: 'e1', type: 'LED_TO', otherId: 'b', isHypothesis: true }]
  const hiddenIds = new Set(['b'])
  expect(buildScene(propsOf(map, { selectedNodeId: 'a', lines, hiddenIds }), false).threads).toEqual([])
  const away = lines.map((line) => ({ ...line, awayIn: 'Childhood', direction: 'in' as const }))
  const [thread] = buildScene(propsOf(map, { selectedNodeId: 'a', lines: away, hiddenIds }), false).threads
  expect(thread).toMatchObject({ away: 'Childhood', guess: true, from: { id: 'b' }, to: { id: 'a' }, other: { id: 'b' } })
})

test('a full part of life shows what came up most from afar, and the rest once it is gone into', () => {
  const often = Array.from({ length: 10 }, (_, i) => mark(`often${i}`, { evidence_count: 3 }))
  const once = Array.from({ length: 20 }, (_, i) =>
    mark(`once${i}`, { last_seen_at: `2026-02-${String(i + 1).padStart(2, '0')}T10:00:00Z` }),
  )
  const elsewhere = mark('elsewhere', { life_area: 'family' })
  const map = mapOf([...once, ...often, elsewhere])
  const held = (more = {}) => buildScene(propsOf(map, more), false).held
  // 24 of the 30 are left: all that came up often, and the latest of the others.
  expect([...held()].sort()).toEqual(['once0', 'once1', 'once2', 'once3', 'once4', 'once5'])
  // What the owner looks at is drawn, and so is everything when they ask for it.
  expect(held({ selectedNodeId: 'once0' }).has('once0')).toBe(false)
  expect(held({ compareNodeId: 'once1' }).has('once1')).toBe(false)
  expect(held({ highlightIds: new Set(['once2']) }).has('once2')).toBe(false)
  expect(held({ everything: true }).size).toBe(0)
  expect([arrival(0), arrival(1)]).toEqual([0, 1])
})

test('a part of life with room for all its runes holds none back', () => {
  const map = mapOf(Array.from({ length: 24 }, (_, i) => mark(`once${i}`)))
  expect(buildScene(propsOf(map), false).held.size).toBe(0)
})
