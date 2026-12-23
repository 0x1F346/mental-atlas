import { type FormEvent, useState } from 'react'

import { api, unwrap } from '../api/client'
import { Icon } from '../icons'
import type { Constellation } from './constellations'

const MAX_NAME = 80
const MAX_NOTE = 2000

interface Props {
  constellation: Constellation
  /** The owner's words were kept: the map is read again. */
  onSaved: () => void
}

/**
 * The owner's own words on a constellation (D-137): what they call it, and a note on it.
 * Ljós is shown both when a conversation touches a rune in it. Which runes are in it
 * does not change, and neither does anything else in the atlas.
 */
export default function ConstellationWords({ constellation, onSaved }: Props) {
  const [writing, setWriting] = useState(false)
  const [name, setName] = useState('')
  const [note, setNote] = useState('')
  const [state, setState] = useState<'idle' | 'saving' | 'failed'>('idle')

  function begin() {
    setName(constellation.ownerName ?? '')
    setNote(constellation.note ?? '')
    setState('idle')
    setWriting(true)
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    setState('saving')
    try {
      unwrap(
        await api.PUT('/api/v1/map/constellations/{constellation_id}', {
          params: { path: { constellation_id: constellation.id } },
          body: { name: name.trim() || null, note: note.trim() || null },
        }),
      )
      setWriting(false)
      setState('idle')
      onSaved()
    } catch {
      setState('failed')
    }
  }

  if (!writing) {
    return (
      <div className="here-words">
        {constellation.note && (
          <blockquote className="here-note" aria-label="Your note">
            {constellation.note}
          </blockquote>
        )}
        <button type="button" className="linklike" onClick={begin}>
          <Icon name="edit" size={14} />
          {constellation.ownerName || constellation.note ? 'Change its name or note' : 'Name it, or write a note'}
        </button>
      </div>
    )
  }

  return (
    <form
      className="here-words writing"
      aria-label="Your words on this constellation"
      onSubmit={save}
      onKeyDown={(event) => {
        // Escape leaves the writing, and goes no further than that.
        if (event.key !== 'Escape') return
        event.stopPropagation()
        setWriting(false)
      }}
    >
      <label>
        What you call it
        <input
          type="text"
          value={name}
          maxLength={MAX_NAME}
          placeholder={constellation.theme?.name ?? constellation.plainName}
          onChange={(event) => setName(event.target.value)}
          autoFocus
        />
      </label>
      <label>
        Your note
        <textarea value={note} maxLength={MAX_NOTE} rows={4} onChange={(event) => setNote(event.target.value)} />
      </label>
      <p className="muted here-says">
        Only you write here. Ljós can read both when you talk about something in this constellation. Leave one empty
        to take it away.
      </p>
      {state === 'failed' && (
        <p role="alert" className="error">
          Could not save. Try again.
        </p>
      )}
      <div className="here-words-actions">
        <button type="submit" disabled={state === 'saving'}>
          Save
        </button>
        <button type="button" className="quiet" onClick={() => setWriting(false)}>
          Cancel
        </button>
      </div>
    </form>
  )
}
