import { useState, type FormEvent } from 'react'

import { api, fileUrl, unwrap, type SignalImport } from '../api/client'
import Dialog from '../shell/Dialog'
import { useSaving } from './useSaving'

type Kind = SignalImport['importer']

/** What a file is, by its name: a health export is a zip or an xml, and a table is a csv. */
export function kindOf(file: File): Kind | null {
  const name = file.name.toLowerCase()
  if (name.endsWith('.csv') || file.type === 'text/csv') return 'csv'
  return /\.(zip|xml)$/.test(name) ? 'apple_health' : null
}

/** The kind of file as the store is told it; some browsers give no type for these. */
function typeOf(file: File, kind: Kind): string {
  if (file.type) return file.type
  if (kind === 'csv') return 'text/csv'
  return file.name.toLowerCase().endsWith('.xml') ? 'text/xml' : 'application/zip'
}

/**
 * Bring a file of the owner's own in. The file goes straight to storage, the worker
 * reads it, and it is removed once read. The same file twice adds nothing.
 */
export default function BringFile({ onSent, onClose }: { onSent: () => void; onClose: () => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [name, setName] = useState('')
  const { busy, error, setError, run } = useSaving()
  const kind = file && kindOf(file)

  function choose(next: File | null) {
    setFile(next)
    setError(next && !kindOf(next) ? 'That kind of file cannot be read here. Use a health export (.zip or .xml) or a .csv file.' : null)
    setName(next ? next.name.replace(/\.[^.]+$/, '').slice(0, 80) : '')
  }

  async function send(event: FormEvent) {
    event.preventDefault()
    if (!file || !kind) return
    const sent = await run(async () => {
      const created = unwrap(await api.POST('/api/v1/signal-imports', { body: { importer: kind, content_type: typeOf(file, kind) } }))
      // The signed link belongs to object storage, not to the API, so it is not in the client.
      const put = await fetch(fileUrl(created.upload.url), { method: created.upload.method, headers: created.upload.headers, body: file })
      if (!put.ok) throw new Error('The file did not arrive.')
      unwrap(
        await api.POST('/api/v1/signal-imports/{import_id}/complete', {
          params: { path: { import_id: created.id } },
          body: { series_name: kind === 'csv' && name.trim() ? name.trim() : null },
        }),
      )
    })
    if (!sent) return
    onSent()
    onClose()
  }

  return (
    <Dialog title="Bring in a file" onCancel={onClose}>
      <form className="stack" onSubmit={send} aria-label="Bring in a file">
        <p>
          An export from the Health app on your phone (your photo there, then “Export All Health Data”), or a .csv with a
          date and a value on each row.
        </p>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <label>
          File
          <input
            data-first
            type="file"
            accept=".zip,.xml,.csv,application/zip,text/xml,text/csv"
            onChange={(event) => choose(event.target.files?.[0] ?? null)}
          />
        </label>
        {kind === 'csv' && (
          <label>
            What it measures, if the file does not say
            <input type="text" value={name} maxLength={80} onChange={(event) => setName(event.target.value)} />
          </label>
        )}
        <button type="submit" disabled={busy || !kind}>
          {busy ? 'Sending…' : 'Bring it in'}
        </button>
        <p className="muted">It is read once and then removed. Only the values are kept, and the same file twice adds nothing.</p>
      </form>
    </Dialog>
  )
}
