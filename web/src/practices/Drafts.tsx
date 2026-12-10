import { useState } from 'react'

import { api, unwrap, type Practice } from '../api/client'
import { aboutLine } from './labels'

interface Props {
  drafts: Practice[]
  generating: boolean
  // What became of the latest asking, once it is no longer on its way.
  outcome: 'written' | 'refused' | 'nothing' | null
  onChange: () => void
}

const OUTCOMES: Record<string, string> = {
  refused: 'A practice was written and did not pass the checks, so it was not kept. You can ask again.',
  nothing: 'Your atlas has nothing from the last weeks to write a practice around yet.',
}

function Draft({ draft, onChange }: { draft: Practice; onChange: () => void }) {
  const [script, setScript] = useState(draft.script)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      onChange()
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not save.')
    } finally {
      setBusy(false)
    }
  }

  function keep() {
    const reworded = script.trim() !== draft.script.trim()
    return run(async () =>
      unwrap(
        await api.PATCH('/api/v1/practices/{practice_id}', {
          params: { path: { practice_id: draft.id } },
          body: reworded ? { script, reviewed: true } : { reviewed: true },
        }),
      ),
    )
  }

  function discard() {
    return run(async () => {
      const answer = await api.DELETE('/api/v1/practices/{practice_id}', { params: { path: { practice_id: draft.id } } })
      if (!answer.response.ok) throw new Error('Could not discard it.')
    })
  }

  return (
    <li className="therapy-item practice-draft">
      <p className="med-what">
        <span className="med-name">{draft.title}</span> <span className="label-chip">Draft</span>
      </p>
      <p className="muted">
        {aboutLine(draft)}
        {draft.written_around && draft.written_around.length > 0 ? ` · Written around: ${draft.written_around.join(', ')}` : ''}
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <label>
        The practice, a step to a paragraph. Change any of it.
        <textarea rows={12} value={script} onChange={(event) => setScript(event.target.value)} />
      </label>
      <div className="row therapy-actions">
        <button type="button" disabled={busy || !script.trim()} onClick={keep}>
          Keep it<span className="visually-hidden">: {draft.title}</span>
        </button>
        <button type="button" className="quiet danger" disabled={busy} onClick={discard}>
          Discard<span className="visually-hidden"> {draft.title}</span>
        </button>
      </div>
    </li>
  )
}

/**
 * Practices written from the atlas (plan v2 section 9.7). Each arrives as a draft:
 * nothing written by a model can be used until the owner has read it and kept it.
 */
export default function Drafts({ drafts, generating, outcome, onChange }: Props) {
  const [asked, setAsked] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function ask() {
    setBusy(true)
    setError(null)
    try {
      unwrap(await api.POST('/api/v1/practices/generate'))
      setAsked(true)
      onChange()
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not work.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section aria-labelledby="practice-drafts-heading" className="therapy-section">
      <h2 id="practice-drafts-heading">Written for you</h2>
      <p className="muted">
        A short practice written around what has been present in your atlas lately. It comes as a draft. Read it, change what you like, and
        keep it only if it suits you.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {generating ? (
        <p role="status" className="muted">
          Being written…
        </p>
      ) : (
        asked && outcome && OUTCOMES[outcome] && <p className="muted">{OUTCOMES[outcome]}</p>
      )}
      {drafts.length > 0 && (
        <ul className="therapy-list" aria-label="Drafts to read">
          {drafts.map((draft) => (
            <Draft key={draft.id} draft={draft} onChange={onChange} />
          ))}
        </ul>
      )}
      <div className="row">
        <button type="button" className="quiet" disabled={busy || generating} onClick={ask}>
          Write one from my atlas
        </button>
      </div>
    </section>
  )
}
