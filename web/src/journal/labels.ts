import type { JournalEntrySummary } from '../api/client'
import type { IconName } from '../icons'

export const WAY_LABELS: Record<JournalEntrySummary['way'], string> = {
  written: 'Written',
  guided: 'Written from a prompt',
  spoken: 'Spoken',
  page: 'Photographed page',
  file: 'Uploaded',
}

export const WAY_ICONS: Record<JournalEntrySummary['way'], IconName> = {
  written: 'page',
  guided: 'page',
  spoken: 'mic',
  page: 'page',
  file: 'upload',
}

/** Where an entry is on its way to the atlas, in the journal's own words. */
export function entryState(entry: JournalEntrySummary): string {
  switch (entry.source_status) {
    case null:
    case undefined:
      return entry.page_status === 'reading' ? 'Reading the page' : 'Draft'
    case 'uploaded':
      return 'Waiting for the file'
    case 'needs_speaker_check':
      return 'Needs you: which voice is yours?'
    case 'needs_review':
      return 'Waiting for you in Review'
    case 'ready':
      return 'In the atlas'
    case 'failed':
      return 'Could not be read'
    default:
      return 'Being read'
  }
}

/** Whether an entry's source has stopped moving, so the page can stop asking. */
export function isResting(entry: JournalEntrySummary): boolean {
  return ['Draft', 'Needs you: which voice is yours?', 'Waiting for you in Review', 'In the atlas', 'Could not be read'].includes(
    entryState(entry),
  )
}

/** The date an entry is about, as the value of a date input, in this device's zone. */
export function dateInputValue(iso: string): string {
  const date = new Date(iso)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}
