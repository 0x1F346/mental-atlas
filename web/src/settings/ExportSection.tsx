import { useCallback, useEffect, useState } from 'react'

import { ApiFailure, api, unwrap, type ExportRecord } from '../api/client'

const POLL_MS = 1500
const when = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} bytes`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`
}

function standing(row: ExportRecord): string {
  if (row.status === 'queued' || row.status === 'running') return 'Being written…'
  if (row.status === 'failed') return 'Could not be written.'
  if (!row.has_file) return 'Replaced by a later export.'
  return row.bytes === null ? 'Ready.' : `Ready, ${fileSize(row.bytes)}.`
}

/** Export (plan v2 section 9.13): ask for the archive of everything and fetch it. */
export default function ExportSection() {
  const [rows, setRows] = useState<ExportRecord[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [asking, setAsking] = useState(false)

  const load = useCallback(async () => {
    try {
      setRows(unwrap(await api.GET('/api/v1/exports')))
    } catch {
      setError('Could not load your exports.')
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/exports')
      .then((result) => !cancelled && setRows(unwrap(result)))
      .catch(() => !cancelled && setError('Could not load your exports.'))
    return () => {
      cancelled = true
    }
  }, [])

  // While one is being written, ask again until it is not.
  const writing = rows?.some((row) => row.status === 'queued' || row.status === 'running') ?? false
  useEffect(() => {
    if (!writing) return
    const timer = setInterval(() => void load(), POLL_MS)
    return () => clearInterval(timer)
  }, [writing, load])

  async function ask() {
    setAsking(true)
    setError(null)
    try {
      unwrap(await api.POST('/api/v1/exports', { body: { kind: 'full' } }))
      await load()
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : 'The export could not be started.')
    } finally {
      setAsking(false)
    }
  }

  async function download(id: string) {
    setError(null)
    try {
      // The link works for a few minutes, so it is asked for when it is wanted.
      const row = unwrap(await api.GET('/api/v1/exports/{export_id}', { params: { path: { export_id: id } } }))
      if (row.download_url) window.open(row.download_url, '_self')
      else await load()
    } catch {
      setError('Could not fetch the file.')
    }
  }

  return (
    <section aria-labelledby="export-heading" className="settings-section">
      <h2 id="export-heading">Export</h2>
      <p className="muted">
        An export is one file that holds everything in this space: your sources and recordings, what was drawn from
        them, your conversations with Ljós, your check-ins and journal, and the record of what you changed or deleted.
        It can be restored into an empty space. Nothing in it is hidden or locked, so keep it somewhere safe.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <button type="button" onClick={ask} disabled={asking || writing}>
        {writing ? 'Writing the export…' : 'Export everything'}
      </button>
      {rows && rows.length > 0 && (
        <ul className="settings-list export-list" aria-label="Exports">
          {rows.map((row) => (
            <li key={row.id} className="export-row">
              <span>
                <span className="export-when">{when.format(new Date(row.requested_at))}</span>{' '}
                <span className="muted" role={row.status === 'failed' ? 'alert' : undefined}>
                  {standing(row)}
                </span>
              </span>
              {row.has_file && (
                <button type="button" className="quiet" onClick={() => download(row.id)}>
                  Download
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
