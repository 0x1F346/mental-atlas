import { NOTICED_LABELS } from './appearance'
import type { NodeType } from '../api/generated/vocabulary'
import type { Landmark } from './types'

export type Noticed = keyof typeof NOTICED_LABELS
export const NOTICED: Noticed[] = ['self', 'therapist', 'ai']

export interface Filters {
  types: Set<NodeType>
  noticed: Set<Noticed>
  sourceId: string
  /** Time status: what the owner set, or an event's past or tentative. */
  times: Set<string>
  /** Goal categories. */
  categories: Set<string>
  /** Draw what is over as brightly as what is not. It hides nothing, so it is no filter. */
  everything: boolean
}

export function noFilters(): Filters {
  return { types: new Set(), noticed: new Set(), sourceId: '', times: new Set(), categories: new Set(), everything: false }
}

export function isFiltering(filters: Filters): boolean {
  return (
    filters.types.size + filters.noticed.size + filters.times.size + filters.categories.size > 0 ||
    filters.sourceId !== ''
  )
}

export function hiddenLandmarks(landmarks: Landmark[], filters: Filters): Set<string> {
  const hidden = new Set<string>()
  for (const mark of landmarks) {
    if (mark.is_self) continue
    const typeHidden = filters.types.size > 0 && !filters.types.has(mark.type)
    const noticedHidden =
      filters.noticed.size > 0 && !mark.noticed_by.some((who) => filters.noticed.has(who))
    const sourceHidden = filters.sourceId !== '' && !mark.source_ids.includes(filters.sourceId)
    // Like every filter, these narrow: a concept with no such label is not a match.
    const timeHidden = filters.times.size > 0 && !filters.times.has(mark.labels?.time_status ?? '')
    const categoryHidden = filters.categories.size > 0 && !filters.categories.has(mark.labels?.category ?? '')
    if (typeHidden || noticedHidden || sourceHidden || timeHidden || categoryHidden) hidden.add(mark.id)
  }
  return hidden
}

export function toggle<T>(set: ReadonlySet<T>, value: T): Set<T> {
  const next = new Set(set)
  if (next.has(value)) next.delete(value)
  else next.add(value)
  return next
}
