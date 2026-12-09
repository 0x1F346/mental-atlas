import type { Homework } from '../api/client'

const when = new Intl.DateTimeFormat(undefined, {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  hour: 'numeric',
  minute: '2-digit',
})
const whenWithYear = new Intl.DateTimeFormat(undefined, {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
})
const dayOnly = new Intl.DateTimeFormat(undefined, { weekday: 'long', day: 'numeric', month: 'long' })

/** "Thursday 11 February at 14:00", with the year when it is not this one. */
export function formatWhen(iso: string): string {
  const date = new Date(iso)
  return (date.getFullYear() === new Date().getFullYear() ? when : whenWithYear).format(date)
}

/** A plain date such as 2027-02-10, read as a day on the owner's own calendar. */
export function formatDay(day: string): string {
  const [year = 1970, month = 1, date = 1] = day.split('-').map(Number)
  return dayOnly.format(new Date(year, month - 1, date))
}

/** The value a `datetime-local` field takes for a moment, in this device's time zone. */
export function toLocalInput(iso: string): string {
  const date = new Date(iso)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/** A `datetime-local` value as a moment with its zone; null when the field is empty or unreadable. */
export function fromLocalInput(value: string): string | null {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date.toISOString()
}

/** Today on this device, as a plain date. */
export function localToday(): string {
  return toLocalInput(new Date().toISOString()).slice(0, 10)
}

export const ORIGIN_LABELS: Record<Homework['origin'], string> = {
  owner: '',
  intention: 'From something you said you meant to do',
  therapist: 'From something your therapist suggested',
}
