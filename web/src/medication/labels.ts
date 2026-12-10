import type { Regimen, Substance } from '../api/client'
import { formatDay } from '../therapy/labels'

export const KIND_LABELS: Record<Substance['kind'], string> = {
  medication: 'Medication',
  supplement: 'Supplement',
  hormone: 'Hormone',
  other: 'Other',
}

export const OUTCOME_LABELS = { taken: 'Taken', skipped: 'Skipped', late: 'Late' } as const
export type Outcome = keyof typeof OUTCOME_LABELS
export const OUTCOMES = Object.keys(OUTCOME_LABELS) as Outcome[]

/** Monday first, as the schedule counts them: 0 is Monday. */
export const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

const pad = (value: number) => String(value).padStart(2, '0')

/** A date on this device's calendar as a plain date, 2027-03-01. */
export function toDay(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/** The moment a plain date starts on this device, for the server to count clock times from. */
export function dayStart(day: string): string {
  const [year = 1970, month = 1, date = 1] = day.split('-').map(Number)
  return new Date(year, month - 1, date).toISOString()
}

/** The plain date a number of days before or after another. */
export function shiftDay(day: string, days: number): string {
  const [year = 1970, month = 1, date = 1] = day.split('-').map(Number)
  return toDay(new Date(year, month - 1, date + days))
}

/** "Every day at 08:00 and 21:30", "Monday and Thursday at 09:00", "As needed". */
export function scheduleLine(schedule: Regimen['schedule']): string {
  if (schedule.kind === 'as_needed') return 'As needed'
  const times = list(schedule.times ?? [])
  if (schedule.kind === 'daily') return `Every day at ${times}`
  return `${list((schedule.weekdays ?? []).map((day) => WEEKDAYS[day] ?? ''))} at ${times}`
}

function list(words: string[]): string {
  if (words.length <= 1) return words.join('')
  return `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`
}

/** "Since Monday 1 February", or "Monday 1 February to Saturday 20 February" once ended. */
export function periodLine(regimen: Pick<Regimen, 'started_on' | 'ended_on'>): string {
  return regimen.ended_on
    ? `${formatDay(regimen.started_on)} to ${formatDay(regimen.ended_on)}`
    : `Since ${formatDay(regimen.started_on)}`
}
