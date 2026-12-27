import { expect, test } from 'vitest'

import { follow, NOWHERE, type Trail } from './trail'

/** Walks: an address, and what the link said it came from. */
function walk(...moves: (string | [string, string])[]): Trail {
  return moves.reduce<Trail>((trail, move) => {
    const [address, from] = typeof move === 'string' ? [move, undefined] : move
    const [pathname = '', search = ''] = address.split('?')
    return follow(trail, { pathname, search: search && `?${search}` }, from)
  }, NOWHERE)
}
const back = (trail: Trail) => trail.before.at(-1)?.pathname ?? (trail.fromAdd ? 'add' : 'atlas')

test('one step back is the way the owner came', () => {
  expect(back(walk(['/therapy', 'add']))).toBe('add')
  expect(back(walk(['/therapy', 'add'], '/sources/s1'))).toBe('/therapy')
  // Back at therapy, the sheet is before it again.
  expect(back(walk(['/therapy', 'add'], '/sources/s1', '/therapy'))).toBe('add')
  // From the card of a rune straight to its source, and back to the atlas.
  expect(back(walk('/atlas', '/sources/s1'))).toBe('atlas')
})

test('a place in the top bar, and the atlas, begin the way anew', () => {
  expect(back(walk(['/sources', 'add'], ['/review', 'top']))).toBe('atlas')
  expect(walk(['/sources', 'add'], '/atlas')).toEqual(NOWHERE)
})

test('a form that was sent is not gone back into', () => {
  expect(back(walk(['/therapy', 'add'], '/sources/new?kind=therapy_session', '/sources/s1'))).toBe('/therapy')
  expect(back(walk(['/record', 'add'], '/sources/s1'))).toBe('add')
  // Nor into a review that was committed, or a source that was retracted.
  expect(back(walk(['/review', 'top'], '/review/s1', ['/sources/s1', 'done']))).toBe('/review')
  // Looking something up in the source leads back to the review.
  expect(back(walk(['/review', 'top'], '/review/s1', '/sources/s1'))).toBe('/review/s1')
})

test('a tab or a page of a list is the same step, and is kept for coming back to', () => {
  const trail = walk(['/sources', 'add'], '/sources?page=2', '/sources/s1', '/sources/s1?tab=about')
  expect(trail.before).toEqual([{ pathname: '/sources', search: '?page=2' }])
})
