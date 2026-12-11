import type { Insight } from '../api/client'

export const SECTIONS = [
  { key: 'came_up', title: 'What came up' },
  { key: 'changed', title: 'What changed' },
  { key: 'practised', title: 'What you practised' },
  { key: 'consider', title: 'One thing to consider' },
] as const

export const KIND_WORDS = {
  weekly_review: 'Week',
  monthly_review: 'Month',
} as const
export type ReviewKind = keyof typeof KIND_WORDS

const DAY = new Intl.DateTimeFormat(undefined, {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
})

export function day(value: string): string {
  return DAY.format(new Date(value))
}

/** "Week to 9 December 2026": the period a review covers, by its last day. */
export function nameOf(review: Pick<Insight, 'kind' | 'period_to' | 'written_at'>): string {
  const word = KIND_WORDS[review.kind as ReviewKind] ?? 'Review'
  return `${word} to ${day(review.period_to ?? review.written_at)}`
}
