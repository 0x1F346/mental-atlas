import type { ReviewWindow, Schemas } from '../api/client'
import type { NodeType } from '../api/generated/vocabulary'
import { PLURALS } from './labels'

export type BulkGroup = Schemas['ReviewBulkIn']['group']

/** How many are read at a time. Few enough to be looked at, and not only scrolled past. */
export const PER_PAGE = 10

/** One kind of thing to decide on: a stop on the way through a review (D-169). */
export interface Step {
  id: string
  title: string
  /** What these are, where the title alone does not say it. */
  says?: string
  /** To look at if the owner likes. A review is not waiting for it (D-188). */
  optional?: boolean
  group: BulkGroup
  nodeType?: NodeType
  items: { key: string; decided: boolean }[]
}

export interface Place {
  step: string
  page: number
}

const slim = (items: readonly { key: string; decision?: unknown }[]) =>
  items.map((item) => ({ key: item.key, decided: Boolean(item.decision) }))

/** Everything a review holds, in the order it is gone through. A stop with nothing in it is left out. */
export function stepsOf(doc: ReviewWindow): Step[] {
  const types = [...new Set(doc.concepts.map((concept) => concept.type))]
  // People first: everything after them is easier to judge when it is clear who is who.
  types.sort((a, b) => Number(b === 'person') - Number(a === 'person'))
  const steps: Step[] = [
    {
      id: 'changes',
      title: 'Suggested changes',
      says: 'Something you said may mean that these, already in your atlas, are no longer right. Nothing changes unless you approve it.',
      group: 'changes',
      items: slim(doc.changes),
    },
    ...types.map((type) => ({
      id: type,
      title: PLURALS[type],
      group: 'concepts' as const,
      nodeType: type,
      items: slim(doc.concepts.filter((concept) => concept.type === type)),
    })),
    {
      id: 'connections',
      title: 'Connections',
      says: 'How one rune bears on another. Any you leave are added as they are when you commit.',
      group: 'relationships',
      items: slim(doc.relationships),
    },
    {
      id: 'unsorted',
      title: 'Unsorted',
      says: 'These seemed to matter and fit nowhere.',
      group: 'unsorted',
      items: slim(doc.unsorted),
    },
    {
      id: 'statements',
      title: 'Everything that was said',
      says: 'What the runes and connections rest on. There is nothing you have to do here: approving a rune approves its words.',
      optional: true,
      group: 'statements',
      items: slim(doc.statements),
    },
  ]
  return steps.filter((step) => step.items.length > 0)
}

export const pagesOf = (step: Step) => Math.max(1, Math.ceil(step.items.length / PER_PAGE))
export const onPage = <T>(items: readonly T[], page: number) => items.slice(page * PER_PAGE, (page + 1) * PER_PAGE)
export const left = (items: Step['items']) => items.filter((item) => !item.decided).length

/** The next page with something still to decide, after this one and then round from the start. */
export function nextPlace(steps: readonly Step[], from: Place | null): Place | null {
  // What is optional is never led to.
  const all = steps.filter((step) => !step.optional).flatMap((step) =>
    Array.from({ length: pagesOf(step) }, (_, page) => ({ step: step.id, page, left: left(onPage(step.items, page)) })),
  )
  const here = from ? all.findIndex((place) => place.step === from.step && place.page === from.page) : -1
  const found = [...all.slice(here + 1), ...all.slice(0, here + 1)].find((place) => place.left > 0)
  return found ? { step: found.step, page: found.page } : null
}
