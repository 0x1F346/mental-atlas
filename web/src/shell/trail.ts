import { useState } from 'react'
import { useLocation } from 'react-router-dom'

/** What a link passes on: opened from the sheet that adds, or from the top bar, where every way begins anew. */
export const FROM_ADD = { from: 'add' } as const
export const FROM_TOP = { from: 'top' } as const
/** Left for good: the review was committed, or the source retracted. There is nothing to go back to. */
export const FROM_DONE = { from: 'done' } as const

export interface Step {
  pathname: string
  search: string
}

export interface Trail {
  /** The page that is open, or null on the atlas. */
  at: Step | null
  before: Step[]
  /** The first page was opened from the sheet that adds, so before it comes the sheet. */
  fromAdd: boolean
}

/** Forms that are passed through: what they made is not left by going back into them. */
const PASSED = new Set(['/record', '/sources/new'])
const NAMES: [RegExp, string][] = [
  [/^\/check-in/, 'the check-in'],
  [/^\/journal\/?$/, 'the journal'],
  [/^\/journal\//, 'the entry'],
  [/^\/therapy\/?$/, 'therapy'],
  [/^\/signals/, 'body signals'],
  [/^\/sources\/?$/, 'your sources'],
  [/^\/sources\//, 'the source'],
  [/^\/review(\/|$)/, 'the review'],
]
const nameOf = (step: Step) => NAMES.find(([path]) => path.test(step.pathname))?.[1] ?? 'where you were'

export const NOWHERE: Trail = { at: null, before: [], fromAdd: false }

/** The way that led to the page now open, after one more move. */
export function follow(trail: Trail, next: Step, from: string | undefined): Trail {
  if (next.pathname === '/atlas') return NOWHERE
  // The same page at another address of its own: a tab, or a page of a list.
  if (trail.at?.pathname === next.pathname) return { ...trail, at: next }
  if (from === 'add') return { at: next, before: [], fromAdd: true }
  if (from === 'top' || !trail.at) return { at: next, before: [], fromAdd: false }
  // Back at a page already passed: what came after it is behind.
  const been = trail.before.findIndex((step) => step.pathname === next.pathname)
  if (been >= 0) return { ...trail, at: next, before: trail.before.slice(0, been) }
  const before = from === 'done' || PASSED.has(trail.at.pathname) ? trail.before : [...trail.before, trail.at]
  return { ...trail, at: next, before }
}

/** Where the cross and Escape lead from the page now open: one step back the way the owner came (D-170). */
export function useTrail(): { to: string; step: Step | 'add' } | null {
  const { pathname, search, state } = useLocation()
  const [trail, setTrail] = useState<Trail>(NOWHERE)
  const onAtlas = pathname === '/atlas'
  if (onAtlas ? trail.at !== null : trail.at?.pathname !== pathname || trail.at.search !== search)
    setTrail(follow(trail, { pathname, search }, (state as { from?: string } | null)?.from))
  const last = trail.before.at(-1)
  if (onAtlas) return null
  if (last) return { to: nameOf(last), step: last }
  return trail.fromAdd ? { to: 'what you can add', step: 'add' } : null
}
