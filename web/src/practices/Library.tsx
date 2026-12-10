import { useState, type FormEvent } from 'react'

import { api, unwrap, type Practice } from '../api/client'
import { aboutLine, KIND_LABELS, KIND_ORDER, steps } from './labels'

interface Props {
  practices: Practice[]
  onChange: () => void
  // Given once the page can hold a session (M24-T4).
  onBegin?: (practice: Practice) => void
}

/**
 * The owner's library: the built-in set, links to apps and pages of their own, and
 * scripts written from their atlas once they have read and kept them.
 */
export default function Library({ practices, onChange, onBegin }: Props) {
  const [title, setTitle] = useState('')
  const [url, setUrl] = useState('')
  const [kind, setKind] = useState<Practice['kind']>('meditation')
  const [minutes, setMinutes] = useState('')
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
    if (!title.trim() || !url.trim()) return
    const length = minutes.trim() === '' ? null : Number(minutes)
    const saved = await run(async () =>
      unwrap(await api.POST('/api/v1/practices', { body: { title, url, kind, minutes: length } })),
    )
    if (saved) {
      setTitle('')
      setUrl('')
      setMinutes('')
    }
  }

  async function remove(practice: Practice) {
    if (!window.confirm(`Remove ${practice.title}? The record of its sessions goes with it; notes you wrote stay.`)) return
    await run(async () => {
      const answer = await api.DELETE('/api/v1/practices/{practice_id}', { params: { path: { practice_id: practice.id } } })
      if (!answer.response.ok) throw new Error('Could not remove it.')
    })
  }

  return (
    <section aria-labelledby="practice-library-heading" className="therapy-section">
      <h2 id="practice-library-heading">Your practices</h2>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <ul className="therapy-list" aria-label="Your practices">
        {practices.map((practice) => (
          <li key={practice.id} className="therapy-item practice-item">
            <p className="med-what">
              <span className="med-name">{practice.title}</span>
            </p>
            <p className="muted">{aboutLine(practice)}</p>
            {practice.script && (
              <details className="therapy-earlier">
                <summary>
                  Read it<span className="visually-hidden">: {practice.title}</span>
                </summary>
                <div className="practice-script">
                  {steps(practice.script).map((step, index) => (
                    <p key={index}>{step}</p>
                  ))}
                </div>
              </details>
            )}
            <div className="row therapy-actions">
              {onBegin && (
                <button type="button" className="small" disabled={busy} onClick={() => onBegin(practice)}>
                  Begin<span className="visually-hidden"> {practice.title}</span>
                </button>
              )}
              {practice.url && (
                <a href={practice.url} target="_blank" rel="noreferrer">
                  Open the link
                </a>
              )}
              {practice.origin !== 'built_in' && (
                <button type="button" className="quiet small danger" disabled={busy} onClick={() => remove(practice)}>
                  Remove<span className="visually-hidden"> {practice.title}</span>
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
      <details className="therapy-earlier">
        <summary>Add a link to an app or page you use</summary>
        <form className="stack med-add" onSubmit={add} aria-label="Add a link">
          <label>
            Name
            <input type="text" value={title} maxLength={120} onChange={(event) => setTitle(event.target.value)} required />
          </label>
          <label>
            Link
            <input type="url" value={url} placeholder="https://" onChange={(event) => setUrl(event.target.value)} required />
          </label>
          <label>
            Kind
            <select value={kind} onChange={(event) => setKind(event.target.value as Practice['kind'])}>
              {KIND_ORDER.map((one) => (
                <option key={one} value={one}>
                  {KIND_LABELS[one]}
                </option>
              ))}
            </select>
          </label>
          <label>
            Minutes (optional)
            <input type="number" min={1} max={240} value={minutes} onChange={(event) => setMinutes(event.target.value)} />
          </label>
          <div className="row">
            <button type="submit" disabled={busy || !title.trim() || !url.trim()}>
              Add this link
            </button>
          </div>
        </form>
      </details>
    </section>
  )
}
