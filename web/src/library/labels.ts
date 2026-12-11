import type { LibraryItem } from '../api/client'

export const KIND_LABELS: Record<LibraryItem['kind'], string> = {
  book: 'Book',
  article: 'Article',
  podcast: 'Podcast',
  video: 'Video',
  other: 'Other',
}

export const STATE_LABELS: Record<LibraryItem['state'], string> = {
  want: 'Want to',
  reading: 'In progress',
  finished: 'Finished',
  set_aside: 'Set aside',
}

export const STATES = Object.keys(STATE_LABELS) as LibraryItem['state'][]
export const KINDS = Object.keys(KIND_LABELS) as LibraryItem['kind'][]

/** What became of the latest asking for suggestions, said plainly. */
export const OUTCOME_LINES: Record<string, string> = {
  unchecked: 'Titles were proposed, but none could be looked up, so none is shown. A title that was not checked is never shown.',
  refused: 'Titles were proposed, and none passed the checks. Nothing is shown.',
  nothing: 'Your atlas has nothing to go on yet.',
}

/** The message of a refusal, whatever was thrown. */
export function said(failure: unknown, otherwise: string): string {
  return failure instanceof Error && failure.message ? failure.message : otherwise
}
