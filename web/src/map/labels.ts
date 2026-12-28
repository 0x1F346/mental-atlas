import { OWNER_FIELDS, type GoalAttributes, type NodeType } from '../api/generated/vocabulary'

/** What each label is called where the owner sets it. */
export const LABEL_NAMES: Record<string, string> = {
  vital_status: 'Living or deceased',
  time_status: 'In your life',
  turning_point: 'Turning point',
  category: 'Part of life',
}

/** Past, Present and Future are how the owner reads the stored values (D-167). */
export const LABEL_VALUES: Record<string, string> = {
  living: 'Living',
  deceased: 'Deceased',
  current: 'Present',
  past: 'Past',
  resolved: 'Resolved',
  turning_point: 'Turning point',
  not_a_turning_point: 'Not a turning point',
  turning_point_said: 'Turning point, in your words',
  turning_point_suggested: 'Possible turning point',
  life_event: 'Life event',
  condition: 'Condition',
  tentative: 'Future',
  open: 'Open',
  reached: 'Reached',
  dropped: 'Let go',
  career: 'Career',
  money: 'Money',
  health: 'Health',
  relationships: 'Relationships',
  personal_growth: 'Personal growth',
  creative_hobby: 'Creative and hobbies',
  travel_experience: 'Travel and experiences',
  home_living: 'Home and living',
}

export const TIME_STATUSES = ['past', 'current', 'tentative', 'resolved'] as const
const GOAL_PROGRESS: readonly NonNullable<GoalAttributes['progress']>[] = ['open', 'reached', 'dropped']
export const GOAL_CATEGORIES = OWNER_FIELDS.goal?.category ?? []

export function labelValue(value: string): string {
  return LABEL_VALUES[value] ?? value.replace(/_/g, ' ')
}

/** The labels the owner can set on a concept of this type, with their allowed values. */
export function ownerFields(type: NodeType): Record<string, readonly string[]> {
  return OWNER_FIELDS[type] ?? {}
}

/** Where something stands: the field that says it for this type, and its values. Null when it has none. */
export function standingOf(type: NodeType): { field: string; values: readonly string[] } | null {
  if (type === 'goal') return { field: 'progress', values: GOAL_PROGRESS }
  const values = ownerFields(type).time_status
  return values ? { field: 'time_status', values } : null
}

/**
 * The `attributes` to send when the owner saves labels, or null when nothing changed.
 * The API replaces all of a concept's fields at once, so the ones not shown here are kept.
 */
export function attributesToSave(
  before: Record<string, unknown>,
  chosen: Record<string, string>,
  type: NodeType,
  typeChanged: boolean,
): Record<string, unknown> | null {
  const fields = Object.keys(ownerFields(type))
  const changed = fields.some((field) => (chosen[field] ?? '') !== String(before[field] ?? ''))
  const carried = typeChanged && fields.some((field) => chosen[field])
  if (!changed && !carried) return null
  // A new type starts with no fields; the API drops the old type's.
  const kept = Object.entries(typeChanged ? {} : before).filter(
    ([field]) => field !== 'is_self' && !fields.includes(field),
  )
  const set = fields.filter((field) => chosen[field]).map((field) => [field, chosen[field]])
  return Object.fromEntries([...kept, ...set])
}

/** Other names as typed, one per comma. */
export function parseNames(text: string): string[] {
  return [...new Set(text.split(',').map((name) => name.trim()).filter(Boolean))]
}
