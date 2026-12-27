import { useState, type FormEvent } from 'react'

import { api, fileUrl, unwrap, type LabResult } from '../api/client'
import { formatDay, localToday } from '../therapy/labels'
import { dayStart, toDay } from './labels'

interface Props {
  results: LabResult[]
  onChange: () => void
}

const FILE_TYPES = 'application/pdf,image/jpeg,image/png,image/webp'

/** Lab results the owner chose to keep, as typed. Nothing reads a value. */
export default function Labs({ results, onChange }: Props) {
  const [on, setOn] = useState(localToday())
  const [name, setName] = useState('')
  const [value, setValue] = useState('')
  const [unit, setUnit] = useState('')
  const [range, setRange] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      onChange()
      return true
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not save.')
      return false
    } finally {
      setBusy(false)
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault()
    if (!name.trim() || !on) return
    const saved = await run(async () => {
      const created = unwrap(
        await api.POST('/api/v1/labs', {
          body: { at: dayStart(on), name, value, unit, range_text: range, content_type: file ? file.type : null },
        }),
      )
      if (file && created.upload) {
        // The signed link belongs to object storage, not to the API, so it is not in the client.
        const put = await fetch(fileUrl(created.upload.url), { method: created.upload.method, headers: created.upload.headers, body: file })
        if (!put.ok) throw new Error('The result was saved, but its file did not arrive.')
      }
    })
    if (saved) {
      setName('')
      setValue('')
      setUnit('')
      setRange('')
      setFile(null)
    }
  }

  async function remove(result: LabResult) {
    if (!window.confirm('Remove this result? Its file goes with it.')) return
    await run(async () => {
      const answer = await api.DELETE('/api/v1/labs/{lab_id}', { params: { path: { lab_id: result.id } } })
      if (!answer.response.ok) throw new Error('Could not remove it.')
    })
  }

  return (
    <section aria-labelledby="labs-heading" className="therapy-section">
      <h2 id="labs-heading">Lab results</h2>
      <p className="muted">Kept as you type them. Nothing here reads a value or compares it with a range.</p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <ul className="therapy-list" aria-label="Lab results">
        {results.map((result) => (
          <li key={result.id} className="therapy-item">
            <p className="med-what">
              <span className="med-name">{result.name}</span>{' '}
              <span className="med-dose">
                {result.value} {result.unit}
              </span>
            </p>
            <p className="muted">
              {formatDay(toDay(new Date(result.at)))}
              {result.range_text ? ` · Range as printed: ${result.range_text}` : ''}
            </p>
            <div className="row therapy-actions">
              {result.file_url && (
                <a href={fileUrl(result.file_url)} target="_blank" rel="noreferrer">
                  Open the file
                </a>
              )}
              <button type="button" className="quiet small danger" disabled={busy} onClick={() => remove(result)}>
                Remove
              </button>
            </div>
          </li>
        ))}
      </ul>
      <details className="therapy-earlier">
        <summary>Add a result</summary>
        <form className="stack med-add" onSubmit={add} aria-label="Add a lab result">
          <label>
            Date
            <input type="date" value={on} onChange={(event) => setOn(event.target.value)} required />
          </label>
          <label>
            What was measured
            <input type="text" value={name} onChange={(event) => setName(event.target.value)} required />
          </label>
          <label>
            Value
            <input type="text" value={value} onChange={(event) => setValue(event.target.value)} />
          </label>
          <label>
            Unit
            <input type="text" value={unit} onChange={(event) => setUnit(event.target.value)} />
          </label>
          <label>
            Range as printed
            <input type="text" value={range} onChange={(event) => setRange(event.target.value)} />
          </label>
          <label>
            File (optional)
            <input type="file" accept={FILE_TYPES} onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
          </label>
          <div className="row">
            <button type="submit" disabled={busy || !name.trim()}>
              Keep this result
            </button>
          </div>
        </form>
      </details>
    </section>
  )
}
