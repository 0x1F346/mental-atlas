import { api, unwrap } from '../api/client'
import { uploadSource } from '../sources/upload'
import { isImage, sendPage } from './page'

/** A file the journal cannot take, with words for the owner. */
export class FileRefused extends Error {}

/** As much text as one entry holds (the server's limit). */
const MAX_TEXT_CHARS = 200_000
const MAX_TITLE_CHARS = 200
/** What the file field offers; a dropped file is checked the same way. */
export const ACCEPTED = 'text/plain,.txt,.md,audio/*,video/*,image/*'

function isRecording(file: File): boolean {
  return file.type.startsWith('audio/') || file.type.startsWith('video/')
}

function isText(file: File): boolean {
  return file.type.startsWith('text/') || /\.(txt|md)$/i.test(file.name)
}

/** The file's name without its ending, as a title. */
export function titleOf(file: File): string {
  return file.name.replace(/\.[^.]+$/, '').trim().slice(0, MAX_TITLE_CHARS)
}

/**
 * Add a file to the journal (plan v2 section 9.3) and return its entry's id.
 * A picture is a photographed page: it is read, and the owner checks the text.
 * A recording goes through the voice note path, like one made here.
 * A text file's words become a draft, for the owner to look over and send.
 */
export async function addFile(file: File): Promise<string> {
  if (isImage(file)) return sendPage(file)
  if (isRecording(file)) {
    const source = await uploadSource(file, {
      kind: 'voice_note',
      title: titleOf(file) || 'Journal recording',
      occurredAt: new Date().toISOString(),
    })
    const entry = unwrap(await api.POST('/api/v1/journal', { body: { way: 'file', body: '', source_id: source.id } }))
    return entry.id
  }
  if (isText(file)) {
    const text = await file.text()
    if (!text.trim()) throw new FileRefused('That file is empty.')
    if (text.length > MAX_TEXT_CHARS) throw new FileRefused('That file is too long for one journal entry.')
    const entry = unwrap(
      await api.POST('/api/v1/journal', { body: { way: 'file', body: text, title: titleOf(file) || null } }),
    )
    return entry.id
  }
  throw new FileRefused('That kind of file cannot be added here. Use a text file, a recording or a picture of a page.')
}
