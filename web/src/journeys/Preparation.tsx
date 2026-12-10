import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'

import { api, unwrap, type ChecklistItem, type Journey, type JourneyEdit } from '../api/client'
import { localInput, said } from './labels'

type Edit = JourneyEdit

interface Props {
  journey: Journey
  onChange: (journey: Journey) => void
}

/**
 * Preparing (plan v2 section 9.8): the intention, the setting, a checklist, who sits
 * with the owner, grounding notes written in advance, a playlist. A journey is not
 * ready with no sitter recorded unless the owner says so in so many words.
 */
export default function Preparation({ journey, onChange }: Props) {
  const [intention, setIntention] = useState(journey.intention)
  const [setting, setSetting] = useState(journey.setting)
  const [planned, setPlanned] = useState(localInput(journey.planned_for))
  const [sitterName, setSitterName] = useState(journey.sitter_name)
  const [sitterContact, setSitterContact] = useState(journey.sitter_contact)
  const [grounding, setGrounding] = useState(journey.grounding_notes)
  const [playlist, setPlaylist] = useState(journey.playlist_url ?? '')
  const [item, setItem] = useState('')
  const [alone, setAlone] = useState(false)
  const [needsSitter, setNeedsSitter] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const [beginning, setBeginning] = useState(false)
  const navigate = useNavigate()

  async function begin() {
    // What is written here goes with it, saved or not: in session nothing can be
    // changed, and the session screen shows only what was kept.
    if (await send({ ...written, stage: 'in_session' })) navigate(`/journeys/${journey.id}/session`)
  }

  async function send(body: Edit): Promise<boolean> {
    setBusy(true)
    setError(null)
    setSaved(false)
    try {
      const answer = await api.PATCH('/api/v1/journeys/{journey_id}', { params: { path: { journey_id: journey.id } }, body })
      if (answer.response.status === 409 && body.stage === 'ready') setNeedsSitter(true)
      onChange(unwrap(answer))
      return true
    } catch (failure) {
      setError(said(failure, 'That did not save.'))
      return false
    } finally {
      setBusy(false)
    }
  }

  const written: Edit = {
    intention,
    setting,
    planned_for: planned ? new Date(planned).toISOString() : null,
    sitter_name: sitterName,
    sitter_contact: sitterContact,
    grounding_notes: grounding,
    playlist_url: playlist,
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (await send(written)) setSaved(true)
  }

  function list(items: ChecklistItem[]) {
    return send({ checklist: items })
  }

  async function add(event: FormEvent) {
    event.preventDefault()
    if (!item.trim()) return
    if (await list([...journey.checklist, { id: '', text: item, done: false, standing: false }])) setItem('')
  }

  const ready = journey.stage === 'ready'
  const hasSitter = Boolean(sitterName.trim() && sitterContact.trim())
  return (
    <>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <section aria-labelledby="journey-checklist-heading" className="therapy-section">
        <h2 id="journey-checklist-heading">Checklist</h2>
        <ul className="journey-checklist" aria-label="Checklist">
          {journey.checklist.map((one) => (
            <li key={one.id}>
              <label>
                <input
                  type="checkbox"
                  checked={one.done}
                  disabled={busy}
                  onChange={() => list(journey.checklist.map((other) => (other.id === one.id ? { ...other, done: !other.done } : other)))}
                />
                {one.text}
              </label>
              {!one.standing && (
                <button
                  type="button"
                  className="quiet small"
                  disabled={busy}
                  onClick={() => list(journey.checklist.filter((other) => other.id !== one.id))}
                >
                  Remove<span className="visually-hidden">: {one.text}</span>
                </button>
              )}
            </li>
          ))}
        </ul>
        <form className="row" onSubmit={add} aria-label="Add to the checklist">
          <label className="grow">
            <span className="visually-hidden">Something else to do first</span>
            <input type="text" value={item} maxLength={300} placeholder="Something else to do first" onChange={(event) => setItem(event.target.value)} />
          </label>
          <button type="submit" className="small" disabled={busy || !item.trim()}>
            Add
          </button>
        </form>
      </section>

      <section aria-labelledby="journey-plan-heading" className="therapy-section">
        <h2 id="journey-plan-heading">What you are preparing</h2>
        <form className="stack journey-form" onSubmit={save} aria-label="What you are preparing">
          <label>
            Planned for (optional)
            <input type="datetime-local" value={planned} onChange={(event) => setPlanned(event.target.value)} />
          </label>
          <label>
            Intention
            <textarea rows={3} value={intention} maxLength={4000} onChange={(event) => setIntention(event.target.value)} />
          </label>
          <label>
            Setting
            <textarea rows={3} value={setting} maxLength={4000} onChange={(event) => setSetting(event.target.value)} />
          </label>
          <fieldset className="journey-sitter">
            <legend>Your sitter</legend>
            <label>
              Their name
              <input type="text" value={sitterName} maxLength={300} onChange={(event) => setSitterName(event.target.value)} />
            </label>
            <label>
              How to reach them
              <input
                type="text"
                value={sitterContact}
                maxLength={300}
                placeholder="A phone number is best"
                onChange={(event) => setSitterContact(event.target.value)}
              />
            </label>
            <p className="muted">A phone number here becomes a button on the session screen that calls them with one tap.</p>
          </fieldset>
          <label>
            Grounding notes
            <textarea
              rows={5}
              value={grounding}
              maxLength={4000}
              aria-describedby="journey-grounding-about"
              onChange={(event) => setGrounding(event.target.value)}
            />
          </label>
          <p id="journey-grounding-about" className="muted">
            Written by you now, for you then. They are shown large on the session screen, exactly as written.
          </p>
          <label>
            Playlist link (optional)
            <input type="url" value={playlist} placeholder="https://" onChange={(event) => setPlaylist(event.target.value)} />
          </label>
          <div className="row">
            <button type="submit" disabled={busy}>
              Save
            </button>
            {saved && (
              <span role="status" className="muted">
                Saved.
              </span>
            )}
          </div>
        </form>
      </section>

      <section aria-labelledby="journey-stage-heading" className="therapy-section">
        <h2 id="journey-stage-heading">{ready ? 'Ready' : 'When it is prepared'}</h2>
        {!ready && (
          <>
            {!hasSitter && (
              <p className="muted">No sitter is recorded yet. A journey is marked ready once someone sits with you and can be reached.</p>
            )}
            <div className="row">
              <button type="button" disabled={busy} onClick={() => send({ ...written, stage: 'ready' })}>
                Mark it ready
              </button>
            </div>
            {needsSitter && !hasSitter && (
              <div className="journey-override">
                <label>
                  <input type="checkbox" checked={alone} onChange={(event) => setAlone(event.target.checked)} />I am going ahead with no sitter
                  recorded. This is my own decision.
                </label>
                <div className="row">
                  <button
                    type="button"
                    className="quiet"
                    disabled={busy || !alone}
                    onClick={() => send({ ...written, stage: 'ready', without_sitter: true })}
                  >
                    Mark it ready without a sitter
                  </button>
                </div>
              </div>
            )}
          </>
        )}
        {ready && (
          <>
            <p>
              {journey.without_sitter
                ? 'Marked ready with no sitter recorded, by your own decision.'
                : `${journey.sitter_name} sits with you.`}
            </p>
            <p className="muted">
              Beginning opens one dark, still screen: your grounding notes, your sitter, your playlist and your bad-day plan. Ljós is away
              until you end the session, and nothing can be changed here meanwhile.
            </p>
            <div className="row">
              {!beginning && (
                <button type="button" disabled={busy} onClick={() => setBeginning(true)}>
                  Begin the session
                </button>
              )}
              {beginning && (
                <>
                  <button type="button" disabled={busy} onClick={begin}>
                    Yes, begin now
                  </button>
                  <button type="button" className="quiet" disabled={busy} onClick={() => setBeginning(false)}>
                    Not yet
                  </button>
                </>
              )}
              <button type="button" className="quiet" disabled={busy} onClick={() => send({ stage: 'preparing' })}>
                Step back to preparing
              </button>
            </div>
          </>
        )}
      </section>
    </>
  )
}
