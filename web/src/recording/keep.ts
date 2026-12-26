import { api, unwrap } from '../api/client'
import { uploadSource } from '../sources/upload'
import type { Take } from './useRecording'

/** The source each take became, so that trying again does not send it a second time. */
const sent = new WeakMap<Take, string>()

/** Sends a take to be transcribed and read. Returns the source it became. */
export async function keepAsSource(
  take: Take,
  kind: 'therapy_session' | 'voice_note',
  title: string,
): Promise<string> {
  const before = sent.get(take)
  if (before) return before
  const source = await uploadSource(take.blob, { kind, title, occurredAt: take.startedAt.toISOString() })
  sent.set(take, source.id)
  return source.id
}

/** The same, with an entry in the journal that points at it. Returns the entry. */
export async function keepAsJournal(take: Take, title: string): Promise<string> {
  const source_id = await keepAsSource(take, 'voice_note', title)
  const entry = unwrap(await api.POST('/api/v1/journal', { body: { way: 'spoken', body: '', source_id } }))
  return entry.id
}
