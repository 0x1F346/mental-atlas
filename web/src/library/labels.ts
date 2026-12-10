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

/** The message of a refusal, whatever was thrown. */
export function said(failure: unknown, otherwise: string): string {
  return failure instanceof Error && failure.message ? failure.message : otherwise
}
