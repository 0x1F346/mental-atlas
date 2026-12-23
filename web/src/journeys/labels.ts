import type { Journey } from '../api/client'

export const STAGE_LABELS: Record<Journey['stage'], string> = {
  preparing: 'Preparing',
  ready: 'Ready',
  in_session: 'In session',
  integrating: 'Integrating',
  closed: 'Closed',
}

export const PHASE_LABELS: Record<string, string> = {
  preparation: 'Before',
  session: 'Recorded in session',
  integration: 'After',
}

/** A day, said plainly. */
export function day(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })
}

/** The value a datetime-local input takes, for an ISO time. */
export function localInput(iso: string | null | undefined): string {
  if (!iso) return ''
  const at = new Date(iso)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}T${pad(at.getHours())}:${pad(at.getMinutes())}`
}

/** A number the device can call, when the contact is one; null when it is something else. */
export function phoneLink(contact: string): string | null {
  const digits = contact.replace(/[\s().-]/g, '')
  return /^\+?\d{5,15}$/.test(digits) ? `tel:${digits}` : null
}

/** The message of a refusal, whatever was thrown. */
export function said(failure: unknown, otherwise: string): string {
  return failure instanceof Error && failure.message ? failure.message : otherwise
}
