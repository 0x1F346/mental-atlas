import { useState, type FormEvent } from 'react'

import { api, ApiFailure, unwrap } from '../api/client'
import { CHAPTER_NAMES, CHAPTERS, yearsOf } from './chapters'
import type { MapDocument } from './types'

type Set = MapDocument['chapters']

/** When the chapters of this life were. With the year of birth, whatever has a date finds its own. */
export default function ChapterYears({ set, onSaved }: { set: Set; onSaved: (set: Set) => void }) {
  const [year, setYear] = useState(set.birth_year === null ? '' : String(set.birth_year))
  const [teens, setTeens] = useState(String(set.adolescence_from))
  const [grown, setGrown] = useState(String(set.adulthood_from))
  const [state, setState] = useState<'idle' | 'saving' | 'saved'>('idle')
  const [error, setError] = useState<string | null>(null)

  async function save(event: FormEvent) {
    event.preventDefault()
    setState('saving')
    setError(null)
    try {
      const saved = unwrap(
        await api.PUT('/api/v1/chapters', {
          body: {
            birth_year: year.trim() === '' ? null : Number(year),
            adolescence_from: Number(teens),
            adulthood_from: Number(grown),
          },
        }),
      )
      setState('saved')
      onSaved(saved)
    } catch (failure) {
      setState('idle')
      setError(failure instanceof ApiFailure ? failure.message : 'That could not be saved. Try again.')
    }
  }

  const edit = (put: (value: string) => void) => (event: { currentTarget: { value: string } }) => {
    put(event.currentTarget.value)
    setState('idle')
  }

  return (
    <form className="chapter-years" aria-label="When your chapters were" onSubmit={save}>
      <label>
        The year you were born
        <input type="number" inputMode="numeric" min={1900} max={2100} value={year} onChange={edit(setYear)} />
      </label>
      <div className="chapter-ages">
        <label>
          Adolescence from age
          <input type="number" inputMode="numeric" min={5} max={40} required value={teens} onChange={edit(setTeens)} />
        </label>
        <label>
          Adulthood from age
          <input type="number" inputMode="numeric" min={5} max={40} required value={grown} onChange={edit(setGrown)} />
        </label>
      </div>
      {set.birth_year !== null && (
        <p className="muted">{CHAPTERS.map((one) => `${CHAPTER_NAMES[one]} ${yearsOf(one, set)}`).join(' · ')}</p>
      )}
      <button type="submit" className="small" disabled={state === 'saving'}>
        {state === 'saving' ? 'Saving…' : 'Save'}
      </button>
      {state === 'saved' && <span role="status">Saved</span>}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </form>
  )
}
