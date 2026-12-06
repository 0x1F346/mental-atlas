/** The model per step that the owner picked for a run. A step left out follows the default. */
export type ModelChoice = Record<string, string>

export const MODEL_SLOTS = ['speakers', 'statements', 'concepts', 'match'] as const
export const EFFORT_SLOTS = ['statements_effort', 'concepts_effort'] as const

export const SLOT_LABELS: Record<string, string> = {
  speakers: 'Who is speaking',
  statements: 'Finding statements',
  concepts: 'Finding concepts and linking them to your atlas',
  match: 'Deciding borderline matches',
  statements_effort: 'Effort for statements',
  concepts_effort: 'Effort for concepts',
}

/** "claude-opus-5-5" reads as "Opus 5.5". Ids come from the server; nothing is listed here. */
export function modelName(id: string): string {
  const parts = id.replace(/^claude-/, '').split('-')
  const words = parts.filter((part) => !/^\d+$/.test(part))
  const numbers = parts.filter((part) => /^\d+$/.test(part))
  if (words.length === 0) return id
  const name = words.map((word) => word.charAt(0).toUpperCase() + word.slice(1)).join(' ')
  return numbers.length ? `${name} ${numbers.join('.')}` : name
}

/** Only what differs from the defaults, so a source keeps following them where it can. */
export function overrides(models: ModelChoice, defaults: ModelChoice): ModelChoice {
  return Object.fromEntries(Object.entries(models).filter(([slot, value]) => defaults[slot] !== value))
}
