import { useEffect, useRef, useState, type FormEvent } from 'react'

import { api, unwrap, type SignalImport } from '../api/client'
import { formatWhen } from '../therapy/labels'

interface Props {
  onChange: () => void
}

type Kind = SignalImport['importer']

const KINDS: Record<Kind, { label: string; accept: string; hint: string }> = {
  apple_health: {
    label: 'Apple Health export',
    accept: '.zip,.xml,application/zip,text/xml',
    hint: 'The export.zip the Health app makes, or the export.xml inside it.',
  },
  csv: {
    label: 'CSV file',
    accept: '.csv,text/csv',
    hint: 'A first row naming the columns: a date or time, a value, and if you like a series and a unit.',
  },
}
const KIND_ORDER: Kind[] = ['apple_health', 'csv']

const FAILURES: Record<string, string> = {
  not_a_health_export: 'That is not a health export this app can read.',
  not_a_csv_file: 'That is not a CSV file this app can read.',
  csv_needs_time_and_value: 'The file needs a column for the date or time and one named “value”.',
  csv_needs_series: 'The file has no series column. Send it again with a name for the series.',
  nothing_to_import: 'Nothing in the file could be read as a value.',
  file_too_large: 'That file is too large.',
}
const POLL_MS = 2000
const dayFormat = new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric' })

/** The kind of file as the store is told it; some browsers give no type for these. */
function typeOf(file: File, kind: Kind): string {
  if (file.type) return file.type
  const name = file.name.toLowerCase()
  if (kind === 'csv') return 'text/csv'
  return name.endsWith('.xml') ? 'text/xml' : 'application/zip'
}

export function statusLine(row: SignalImport): string {
  if (row.status === 'waiting') return 'Waiting for the file'
  if (row.status === 'queued') return 'Being read'
  if (row.status === 'failed') return FAILURES[row.error ?? ''] ?? 'The file could not be read.'
  const added = row.points_added === 0 ? 'Nothing new: every value was already here.' : `${row.points_added} new values.`
  if (!row.range_from || !row.range_to) return added
  return `Values from ${dayFormat.format(new Date(row.range_from))} to ${dayFormat.format(new Date(row.range_to))}. ${added}`
}

/**
 * Bring a file of the owner's own in. The file goes straight to storage, the worker
 * reads it, and it is removed once read. The same file twice adds nothing.
 */
export default function Imports({ onChange }: Props) {
  const [kind, setKind] = useState<Kind>('apple_health')
  const [file, setFile] = useState<File | null>(null)
  const [seriesName, setSeriesName] = useState('')
  const [rows, setRows] = useState<SignalImport[]>([])
  const [tick, setTick] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const chosen = KINDS[kind]
  // The imports the worker had not finished at the last look.
  const open = useRef(new Set<string>())

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    api
      .GET('/api/v1/signal-imports')
      .then((result) => {
        if (cancelled) return
        const listed = unwrap(result).imports
        setRows(listed)
        // A file that has just been read changes what the page shows.
        const finished = listed.some((row) => open.current.has(row.id) && row.status !== 'queued')
        open.current = new Set(listed.filter((row) => row.status === 'queued').map((row) => row.id))
        if (finished) onChange()
        if (listed.some((row) => row.status === 'queued')) timer = setTimeout(() => setTick((value) => value + 1), POLL_MS)
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [tick, onChange])

  async function send(event: FormEvent) {
    event.preventDefault()
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      const contentType = typeOf(file, kind)
      const created = unwrap(await api.POST('/api/v1/signal-imports', { body: { importer: kind, content_type: contentType } }))
      // The signed link belongs to object storage, not to the API, so it is not in the client.
      const put = await fetch(created.upload.url, { method: created.upload.method, headers: created.upload.headers, body: file })
      if (!put.ok) throw new Error('The file did not arrive.')
      unwrap(
        await api.POST('/api/v1/signal-imports/{import_id}/complete', {
          params: { path: { import_id: created.id } },
          body: { series_name: kind === 'csv' && seriesName.trim() ? seriesName.trim() : null },
        }),
      )
      setFile(null)
      setSeriesName('')
      ;(event.target as HTMLFormElement).reset()
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'The file could not be sent.')
    } finally {
      setBusy(false)
      setTick((value) => value + 1)
    }
  }

  const sent = rows.filter((row) => row.status !== 'waiting')
  return (
    <section aria-labelledby="signal-import-heading" className="therapy-section">
      <h2 id="signal-import-heading">Bring a file in</h2>
      <p className="muted">
        The file is read once and then removed; only the values are kept. Sending the same file again adds nothing twice. What a file
        brings starts switched off, for you to choose what is charted.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <form className="stack med-add" onSubmit={send} aria-label="Bring a file in">
        <label>
          Kind of file
          <select value={kind} onChange={(event) => setKind(event.target.value as Kind)}>
            {KIND_ORDER.map((one) => (
              <option key={one} value={one}>
                {KINDS[one].label}
              </option>
            ))}
          </select>
        </label>
        <label>
          File
          <input type="file" accept={chosen.accept} onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
          <span className="muted">{chosen.hint}</span>
        </label>
        {kind === 'csv' && (
          <label>
            Series name, when the file has no series column
            <input type="text" value={seriesName} maxLength={80} onChange={(event) => setSeriesName(event.target.value)} />
          </label>
        )}
        <div className="row">
          <button type="submit" disabled={busy || !file}>
            {busy ? 'Sending…' : 'Send this file'}
          </button>
        </div>
      </form>
      {sent.length > 0 && (
        <ul className="therapy-list" aria-label="Files brought in">
          {sent.map((row) => (
            <li key={row.id} className="therapy-item">
              <p className="med-what">
                <span className="med-name">{KINDS[row.importer].label}</span>{' '}
                <span className="muted">{formatWhen(row.created_at)}</span>
              </p>
              <p className={row.status === 'failed' ? 'error' : 'muted'} role={row.status === 'queued' ? 'status' : undefined}>
                {statusLine(row)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
