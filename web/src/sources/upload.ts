import { api, fileUrl, unwrap, type Source } from '../api/client'
import type { ModelChoice } from './models'

interface FileSource {
  kind: Source['kind']
  title: string
  /** When it happened, as an ISO time. */
  occurredAt: string
  expectedNames?: string[]
  /** How many voices the recording has, when it is not what its kind implies. */
  voices?: number
  models?: ModelChoice
}

/**
 * Add a file as a source: ask for an upload link, send the file straight to object
 * storage through it, then confirm, which queues processing. Used for uploads and for
 * recordings made in the browser.
 */
export async function uploadSource(file: Blob, details: FileSource): Promise<Source> {
  // Only the type itself: a recorder adds parameters such as the codec.
  const contentType = (file.type.split(';')[0] ?? '').trim() || 'application/octet-stream'
  const created = unwrap(
    await api.POST('/api/v1/sources', {
      body: {
        kind: details.kind,
        title: details.title,
        occurred_at: details.occurredAt,
        expected_names: details.expectedNames ?? [],
        content_type: contentType,
        models: details.models,
        voices: details.voices,
      },
    }),
  )
  const upload = created.upload
  if (!upload) throw new Error('The server did not return an upload link.')
  // The signed link belongs to object storage, not to the API, so it is not in the client.
  const put = await fetch(fileUrl(upload.url), { method: upload.method, headers: upload.headers, body: file })
  if (!put.ok) throw new Error('The upload failed.')
  return unwrap(
    await api.POST('/api/v1/sources/{source_id}/complete', {
      params: { path: { source_id: created.source.id } },
    }),
  )
}
