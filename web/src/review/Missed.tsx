import { useEffect, useState } from 'react'

import { api, unwrap, type Missed as MissedNote } from '../api/client'
import { CORE_NODE_TYPES, type NodeType } from '../api/generated/vocabulary'
import { TYPE_LABELS } from '../map/appearance'
import { useSaving } from '../signals/useSaving'
import { MAX_NOTE } from './Note'

const OTHERS: Record<string, string> = {
  connection: 'A connection between two runes',
  change: 'A change to something already there',
  other: 'Something else',
}

function kindOf(about: string): string {
  return OTHERS[about] ?? TYPE_LABELS[about as NodeType] ?? about
}

/** What should have been found in a source and was not, said by the owner (D-179). */
export default function Missed({ sourceId }: { sourceId: string }) {
  const [missed, setMissed] = useState<MissedNote[]>([])
  const [about, setAbout] = useState('')
  const [text, setText] = useState('')
  const { busy, error, setError, run } = useSaving()
  const path = { source_id: sourceId }

  useEffect(() => {
    api
      .GET('/api/v1/sources/{source_id}/review/missed', { params: { path: { source_id: sourceId } } })
      .then((result) => setMissed(unwrap(result)))
      .catch(() => setError('Could not load what you said was missed.'))
  }, [sourceId, setError])

  async function add() {
    const saved = await run(async () => {
      setMissed(unwrap(await api.POST('/api/v1/sources/{source_id}/review/missed', { params: { path }, body: { about, text } })))
    })
    if (saved) setText('')
  }

  return (
    <details className="card review-missed">
      <summary>Something was missed{missed.length > 0 ? ` (${missed.length})` : ''}</summary>
      <p className="muted">
        Say what should have been found here and was not. It is for making the pipeline better: it adds nothing to your
        atlas.
      </p>
      {missed.length > 0 && (
        <ul>
          {missed.map((one) => (
            <li key={one.id}>
              <span>
                <span className="tag">{kindOf(one.about)}</span> {one.text}
              </span>
              <button
                type="button"
                className="quiet small"
                aria-label={`Remove “${one.text}”`}
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    setMissed(
                      unwrap(
                        await api.DELETE('/api/v1/sources/{source_id}/review/missed/{note_id}', {
                          params: { path: { ...path, note_id: one.id } },
                        }),
                      ),
                    )
                  })
                }
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      <form
        className="stack"
        aria-label="Something was missed"
        onSubmit={(event) => {
          event.preventDefault()
          void add()
        }}
      >
        <label>
          What kind of thing
          <select value={about} onChange={(event) => setAbout(event.target.value)} required>
            <option value="">Choose</option>
            {[...CORE_NODE_TYPES, ...Object.keys(OTHERS)].map((kind) => (
              <option key={kind} value={kind}>
                {kindOf(kind)}
              </option>
            ))}
          </select>
        </label>
        <label>
          What was missed
          <textarea value={text} onChange={(event) => setText(event.target.value)} rows={2} required maxLength={MAX_NOTE} />
        </label>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <div className="row">
          <button type="submit" className="small" disabled={busy || !about || !text.trim()}>
            Keep this
          </button>
        </div>
      </form>
    </details>
  )
}
