import { expect, test } from 'vitest'

import { placeBeside, type Rect } from './place'

const room: Rect = { left: 10, top: 80, width: 980, height: 700 }
const size = { width: 300, height: 120 }

test('a hint stands on the first side that has room, and points at the middle of what it explains', () => {
  const target = { left: 480, top: 400, width: 40, height: 40 }
  expect(placeBeside(target, size, room, [], ['right', 'left'])).toEqual({ side: 'right', x: 536, y: 360, point: 60 })
  // A panel on the right: it goes to the left instead.
  const panel = { left: 600, top: 0, width: 400, height: 800 }
  expect(placeBeside(target, size, room, [panel], ['right', 'left'])).toEqual({ side: 'left', x: 164, y: 360, point: 60 })
})

test('in a corner it is kept on the screen and its point still finds the target', () => {
  const ljos = { left: 900, top: 680, width: 90, height: 100 }
  const spot = placeBeside(ljos, size, room, [], ['above'])
  expect(spot).toEqual({ side: 'above', x: 690, y: 544, point: 255 })
  expect(spot.x + spot.point).toBe(945)
})

test('beside a row of buttons it is lined up with the edge of its target instead', () => {
  const ljos = { left: 820, top: 680, width: 100, height: 100 }
  const buttons = { left: 930, top: 500, width: 50, height: 280 }
  expect(placeBeside(ljos, size, room, [buttons], ['above'])).toEqual({ side: 'above', x: 620, y: 544, point: 250 })
})

test('with no free side it takes the one that covers least', () => {
  const target = { left: 40, top: 100, width: 40, height: 40 }
  const small = { left: 10, top: 80, width: 340, height: 300 }
  expect(placeBeside(target, size, small, [{ left: 0, top: 150, width: 400, height: 40 }], ['above', 'below']).side).toBe('below')
})
