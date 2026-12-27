import type { Source } from '../api/client'
import type { IconName } from '../icons'

export const STATUS_LABELS: Record<Source['status'], string> = {
  open: 'Conversation in progress',
  uploaded: 'Waiting for the file',
  transcribing: 'Transcribing',
  needs_speaker_check: 'Needs you: which voice is yours?',
  extracting: 'Extracting',
  needs_review: 'Needs you: review what was found',
  placing: 'Placing in your atlas',
  ready: 'Ready',
  failed: 'Failed',
}

export const KIND_LABELS: Record<Source['kind'], string> = {
  therapy_session: 'Therapy session',
  voice_note: 'Voice note',
  journal: 'Journal entry',
  archive: 'Archive item',
  chat: 'Conversation with Ljós',
  check_in: 'Check-in note',
  note: 'Note',
  answer: 'Answer to a question',
  test_data: 'Test data',
}

/** In a list to choose from, one word where one will do (D-173). */
export const KIND_SHORT: Record<Source['kind'], string> = {
  therapy_session: 'Therapy',
  voice_note: 'Voice note',
  journal: 'Journal',
  archive: 'Archive',
  chat: 'Ljós',
  check_in: 'Check-in',
  note: 'Note',
  answer: 'Answer',
  test_data: 'Test data',
}

export const KIND_ICONS: Record<Source['kind'], IconName> = {
  therapy_session: 'waveform',
  voice_note: 'mic',
  journal: 'page',
  archive: 'page',
  chat: 'talk',
  check_in: 'page',
  note: 'page',
  answer: 'page',
  test_data: 'page',
}

export const STAGE_LABELS: Record<string, string> = {
  chat: 'Gather the conversation',
  media: 'Prepare audio',
  transcribe: 'Transcribe',
  clean_turns: 'Tidy the turns',
  segment_text: 'Read text',
  import: 'Import test data',
  speakers: 'Identify voices',
  statements: 'Extract statements',
  concepts: 'Extract concepts',
  commit: 'Save to the atlas',
  embed: 'Index',
  place: 'Place in the atlas',
}

export function isSettled(status: Source['status']): boolean {
  return (
    status === 'ready' ||
    status === 'open' ||
    status === 'failed' ||
    status === 'needs_speaker_check' ||
    status === 'needs_review'
  )
}

export function formatTime(ms: number | null | undefined): string {
  if (ms == null) return ''
  const total = Math.floor(ms / 1000)
  const minutes = Math.floor(total / 60)
  const seconds = String(total % 60).padStart(2, '0')
  return `${minutes}:${seconds}`
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { dateStyle: 'medium' })
}

export function formatLongDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { dateStyle: 'full' })
}

type Spend = NonNullable<Source['total_spend']>

/** An estimated cost in US dollars: cents for small sums, never a false zero. */
export function formatCost(usd: number): string {
  if (usd === 0) return '$0.00'
  if (usd < 0.01) return 'under $0.01'
  return `$${usd.toFixed(2)}`
}

/** "$0.42 · 12 calls", with a note when some calls have no price configured. */
export function formatSpend(spend: Spend): string {
  const calls = `${spend.calls} ${spend.calls === 1 ? 'call' : 'calls'}`
  const unpriced = spend.unpriced_calls > 0 ? `, ${spend.unpriced_calls} with no price set` : ''
  return `${formatCost(spend.cost_usd)} · ${calls}${unpriced}`
}
