import type { Experiment } from '../api/client'

const DAY = 86_400_000

/** A date as a date input holds it, in the owner's own day. */
export function dateInput(at: Date): string {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}`
}

/** Four weeks from a first day, that day included. */
export function fourWeeksFrom(first: string): string {
  const [year = 1970, month = 1, day = 1] = first.split('-').map(Number)
  return dateInput(new Date(new Date(year, month - 1, day).getTime() + 27 * DAY + DAY / 2))
}

/** A day known only by its date, said plainly. */
export function day(date: string): string {
  const [year = 1970, month = 1, dayOfMonth = 1] = date.split('-').map(Number)
  return new Date(year, month - 1, dayOfMonth).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })
}

/** Where an experiment stands, in a few words. It says nothing of how it is going. */
export function stateLine(experiment: Experiment): string {
  if (experiment.state === 'closed') return 'Closed'
  if (experiment.ended) return 'Its last day has passed'
  return 'Running'
}

/** The message of a refusal, whatever was thrown. */
export function said(failure: unknown, otherwise: string): string {
  return failure instanceof Error && failure.message ? failure.message : otherwise
}
