import type { SignalSeries } from '../api/client'

const dayFormat = new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
const numberFormat = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 })

/** A value with its unit, as the owner would say it. */
export function valueLine(value: number, unit: string): string {
  return unit ? `${numberFormat.format(value)} ${unit}` : numberFormat.format(value)
}

/** A value alone, for where its unit is written smaller. */
export function numberLine(value: number): string {
  return numberFormat.format(value)
}

/** The time a series covers. It says where the values are, never how many or how often. */
export function spanLine(series: SignalSeries): string {
  if (!series.first_at || !series.last_at) return 'No values yet'
  const first = dayFormat.format(new Date(series.first_at))
  const last = dayFormat.format(new Date(series.last_at))
  return first === last ? `Values on ${first}` : `Values from ${first} to ${last}`
}

/** When the latest value was, for its card: the time today, and otherwise the day. */
export function latestLine(iso: string): string {
  const at = new Date(iso)
  const now = new Date()
  if (at.toDateString() === now.toDateString()) {
    return `Today, ${at.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })}`
  }
  const year = at.getFullYear() === now.getFullYear() ? undefined : ('numeric' as const)
  return at.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year })
}

export function originLine(series: SignalSeries): string {
  if (series.origin === 'manual') return 'Entered by hand'
  return series.importer === 'apple_health' ? 'From a health export' : 'From a file'
}

/** Now, in the form a date-and-time field holds. */
export function localNow(): string {
  const now = new Date()
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}
