import type { ReviewRelationship } from '../api/client'
import { sentenceOf } from '../map/relationships'

export const VERDICT_LABELS = { approved: 'Approved', edited: 'Edited', rejected: 'Rejected' } as const

export const SPEAKERS = { self: 'Me', therapist: 'My therapist', other: 'Someone else' } as const

export const REASON_LABELS = {
  wrong_quote: 'Wrong quote',
  wrong_speaker: 'Wrong speaker',
  wrong_type: 'Wrong type',
  over_reach: 'Reads too much into it',
  duplicate: 'Duplicate',
  other: 'Other',
} as const

export function relationshipLabel(r: Pick<ReviewRelationship, 'type' | 'from_end' | 'to_end'>): string {
  return sentenceOf(r.from_end.name, r.type, r.to_end.name)
}
