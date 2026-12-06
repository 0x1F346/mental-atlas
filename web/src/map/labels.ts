import { OWNER_FIELDS, type NodeType } from '../api/generated/vocabulary'

/** What each label is called where the owner sets it. */
export const LABEL_NAMES: Record<string, string> = {
  vital_status: 'Living or deceased',
  time_status: 'In your life',
  category: 'Part of life',
}

export const LABEL_VALUES: Record<string, string> = {
  living: 'Living',
  deceased: 'Deceased',
  current: 'Current',
  past: 'Past',
  tentative: 'Tentative',
  career: 'Career',
  money: 'Money',
  health: 'Health',
  relationships: 'Relationships',
  personal_growth: 'Personal growth',
  creative_hobby: 'Creative and hobbies',
  travel_experience: 'Travel and experiences',
  home_living: 'Home and living',
}

export const TIME_STATUSES = ['current', 'past', 'tentative'] as const
export const GOAL_CATEGORIES = OWNER_FIELDS.goal?.category ?? []

export function labelValue(value: string): string {
  return LABEL_VALUES[value] ?? value.replace(/_/g, ' ')
}

/** The labels the owner can set on a concept of this type, with their allowed values. */
export function ownerFields(type: NodeType): Record<string, readonly string[]> {
  return OWNER_FIELDS[type] ?? {}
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
