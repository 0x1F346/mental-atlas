import type { Practice } from '../api/client'

export const KIND_LABELS: Record<Practice['kind'], string> = {
  meditation: 'Meditation',
  breathwork: 'Breathing',
  guided: 'Guided',
  other: 'Other',
}

export const KIND_ORDER: Practice['kind'][] = ['meditation', 'breathwork', 'guided', 'other']

const ORIGIN_LABELS: Record<Practice['origin'], string> = {
  built_in: 'Built in',
  link: 'Your own link',
  generated: 'Written from your atlas',
}

/** What a practice is, in one line under its name. */
export function aboutLine(practice: Practice): string {
  const parts = [KIND_LABELS[practice.kind], ORIGIN_LABELS[practice.origin]]
  if (practice.minutes) parts.push(practice.minutes === 1 ? 'about a minute' : `about ${practice.minutes} minutes`)
  return parts.join(' · ')
}

/** A script as the steps it is written in: one to a paragraph. */
export function steps(script: string): string[] {
  return script
    .split(/\n\s*\n/)
    .map((step) => step.trim())
    .filter(Boolean)
}
