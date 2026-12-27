import { useEffect, useRef, useState } from 'react'

import { api, unwrap, type SignalImport } from '../api/client'
import { formatWhen } from '../therapy/labels'

const KINDS: Record<SignalImport['importer'], string> = { apple_health: 'Health export', csv: 'CSV file' }

const FAILURES: Record<string, string> = {
  not_a_health_export: 'That is not a health export this app can read.',
  not_a_csv_file: 'That is not a CSV file this app can read.',
  csv_needs_time_and_value: 'The file needs a column for the date or time and one named “value”.',
  csv_needs_series: 'The file does not say what it measures. Bring it in again with a name for it.',
  nothing_to_import: 'Nothing in the file could be read as a value.',
  file_too_large: 'That file is too large.',
}
const POLL_MS = 2000
const dayFormat = new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric' })

export function statusLine(row: SignalImport): string {
  if (row.status === 'waiting') return 'Waiting for the file'
  if (row.status === 'queued') return 'Being read'
  if (row.status === 'failed') return FAILURES[row.error ?? ''] ?? 'The file could not be read.'
  const added = row.points_added === 0 ? 'Nothing new: every value was already here.' : `${row.points_added} new values.`
  if (!row.range_from || !row.range_to) return added
  return `Values from ${dayFormat.format(new Date(row.range_from))} to ${dayFormat.format(new Date(row.range_to))}. ${added}`
}

/** The files that were brought in, and what became of each. `sent` changes when one is sent. */
export default function Imports({ sent, onRead }: { sent: number; onRead: () => void }) {
  const [rows, setRows] = useState<SignalImport[]>([])
  const [tick, setTick] = useState(0)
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
        if (finished) onRead()
        if (listed.some((row) => row.status === 'queued')) timer = setTimeout(() => setTick((value) => value + 1), POLL_MS)
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [sent, tick, onRead])

  // One whose file never arrived is not listed.
  const arrived = rows.filter((row) => row.status !== 'waiting')
  if (arrived.length === 0) return null
  return (
    <section aria-labelledby="signal-import-heading" className="signal-more">
      <h2 id="signal-import-heading">Files you brought in</h2>
      <ul className="signal-rows" aria-label="Files brought in">
        {arrived.map((row) => (
          <li key={row.id}>
            <div>
              <p>
                {KINDS[row.importer]} <span className="muted">{formatWhen(row.created_at)}</span>
              </p>
              <p className={row.status === 'failed' ? 'error' : 'muted'} role={row.status === 'queued' ? 'status' : undefined}>
                {statusLine(row)}
              </p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
