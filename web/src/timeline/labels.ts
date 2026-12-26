import type { TimelineEntry } from '../api/client'
import { MEDICATION } from '../features'

export type Lane = 'sources' | 'events' | 'appointments' | 'medication' | 'calendar' | 'practices' | 'journeys' | 'experiments'

const ALL_LANES: { lane: Lane; label: string }[] = [
  { lane: 'sources', label: 'Sources' },
  { lane: 'events', label: 'Events' },
  { lane: 'appointments', label: 'Appointments' },
  { lane: 'medication', label: 'Medication' },
  { lane: 'practices', label: 'Practices' },
  { lane: 'journeys', label: 'Journeys' },
  { lane: 'experiments', label: 'Experiments' },
  { lane: 'calendar', label: 'Calendar' },
]

/** The lanes on screen. Medication is away for now (D-130). */
export const LANES = ALL_LANES.filter((one) => MEDICATION || one.lane !== 'medication')

export function laneOf(entry: TimelineEntry): Lane {
  if (entry.kind === 'source') return 'sources'
  if (entry.kind === 'event') return 'events'
  if (entry.kind === 'appointment') return 'appointments'
  if (entry.kind === 'calendar') return 'calendar'
  if (entry.kind === 'practice_session') return 'practices'
  if (entry.kind === 'journey') return 'journeys'
  if (entry.kind === 'experiment') return 'experiments'
  return 'medication'
}

const SOURCE_KINDS: Record<string, string> = {
  therapy_session: 'Therapy session',
  voice_note: 'Voice note',
  journal: 'Journal',
  archive: 'From an archive',
  chat: 'Talk with Ljós',
  note: 'Note',
  answer: 'Answer to a question',
  test_data: 'Test data',
}

/** What sort of thing an entry is, in a word or two. */
export function kindLabel(entry: TimelineEntry): string {
  switch (entry.kind) {
    case 'source':
      return SOURCE_KINDS[entry.sub_kind ?? ''] ?? 'Source'
    case 'event':
      return entry.planned ? 'Planned event' : 'Event'
    case 'appointment':
      return 'Appointment'
    case 'calendar':
      return 'Calendar'
    case 'practice_session':
      return 'Practice'
    case 'journey':
      return entry.planned ? 'Planned journey' : 'Journey'
    case 'experiment':
      return entry.planned ? 'Planned experiment' : 'Experiment'
    case 'regimen_started':
      return 'Started'
    case 'regimen_changed':
      return 'Dose changed'
    default:
      return 'Ended'
  }
}

/** Where an entry leads, when it leads anywhere. */
export function linkOf(entry: TimelineEntry): string | null {
  if (entry.kind === 'source') return entry.ref_id ? `/sources/${entry.ref_id}` : null
  if (entry.kind === 'event') return entry.ref_id ? `/atlas?node=${entry.ref_id}` : '/atlas'
  if (entry.kind === 'appointment') return '/therapy'
  if (entry.kind === 'calendar') return null
  if (entry.kind === 'practice_session') return '/practices'
  if (entry.kind === 'journey') return entry.ref_id ? `/journeys/${entry.ref_id}` : '/journeys'
  if (entry.kind === 'experiment') return entry.ref_id ? `/experiments/${entry.ref_id}` : '/experiments'
  return '/medication'
}

const dayFormat = new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })
const utcDayFormat = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
})
const monthFormat = new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric' })
const utcMonthFormat = new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric', timeZone: 'UTC' })
const timeFormat = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' })
const utcMonthOnly = new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric', timeZone: 'UTC' })

/** When an entry was. A plain date is read as that date wherever the owner is. */
export function whenLine(entry: TimelineEntry): string {
  const at = new Date(entry.at)
  if (!entry.date_only) return `${dayFormat.format(at)}, ${timeFormat.format(at)}`
  if (entry.kind === 'event') {
    if (entry.sub_kind === 'year') return String(at.getUTCFullYear())
    if (entry.sub_kind === 'month') return utcMonthOnly.format(at)
    if (entry.sub_kind === 'approximate') return `Around ${utcDayFormat.format(at)}`
  }
  return utcDayFormat.format(at)
}

export function monthOf(entry: TimelineEntry): string {
  const at = new Date(entry.at)
  return entry.date_only ? utcMonthFormat.format(at) : monthFormat.format(at)
}

/** A regimen entry in one line, for a marker on a chart. */
export function regimenLine(entry: TimelineEntry): string {
  return `${kindLabel(entry)}: ${entry.title}${entry.detail ? `, ${entry.detail}` : ''}`
}

/** The regimen entries of a line as markers for a chart. A plain date is drawn on that
 * date of the owner's own calendar, at midday. */
export function regimenMarkers(entries: TimelineEntry[]): { at: Date; label: string }[] {
  // Medication is away for now (D-130), on every chart.
  if (!MEDICATION) return []
  return entries
    .filter((entry) => laneOf(entry) === 'medication')
    .map((entry) => {
      const utc = new Date(entry.at)
      return { at: new Date(utc.getUTCFullYear(), utc.getUTCMonth(), utc.getUTCDate(), 12), label: regimenLine(entry) }
    })
}
