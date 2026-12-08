import { useEffect, useId, useState, type FormEvent, type KeyboardEvent } from 'react'

import { api, unwrap, type CheckIn } from '../api/client'

const STEPS = [1, 2, 3, 4, 5] as const
// What each step of a scale means, lowest first. Read by a screen reader and shown for the choice made.
const MOOD = ['Very low', 'Low', 'Okay', 'Good', 'Very good']
const ENERGY = ['Drained', 'Low', 'Okay', 'Good', 'Full']
const SLEEP = ['Very poor', 'Poor', 'Okay', 'Good', 'Very good']
const MAX_TAGS = 8
const MAX_TAG_CHARS = 40
const FAILED = 'Could not save the check-in. Nothing was lost; try again.'

function Scale({
  name,
  words,
  value,
  onChange,
}: {
  name: string
  words: string[]
  value: number | null
  onChange: (value: number) => void
}) {
  const id = useId()
  return (
    <fieldset className="checkin-scale">
      <legend>
        {name}
        <span className="checkin-chosen" aria-hidden="true">
          {value ? words[value - 1] : ''}
        </span>
      </legend>
      <div className="checkin-steps">
        {STEPS.map((step) => (
          <label key={step} className={value === step ? 'checkin-step chosen' : 'checkin-step'}>
            <input
              type="radio"
              name={id}
              className="visually-hidden"
              checked={value === step}
              onChange={() => onChange(step)}
              aria-label={`${name}: ${words[step - 1]}, ${step} of 5`}
            />
            <span aria-hidden="true">{step}</span>
          </label>
        ))}
      </div>
      <div className="checkin-ends" aria-hidden="true">
        <span>{words[0]}</span>
        <span>{words[4]}</span>
      </div>
    </fieldset>
  )
}

/**
 * The check-in control (plan v2 section 9.2): mood and energy in two taps; sleep, tags and a
 * few words if wanted. The numbers are saved as given. A note goes to the pipeline and waits
 * for review like any other source.
 */
export default function CheckInForm({ onSaved }: { onSaved: (saved: CheckIn) => void }) {
  const [mood, setMood] = useState<number | null>(null)
  const [energy, setEnergy] = useState<number | null>(null)
  const [sleepHours, setSleepHours] = useState('')
  const [sleepQuality, setSleepQuality] = useState<number | null>(null)
  const [tags, setTags] = useState<string[]>([])
  const [known, setKnown] = useState<string[]>([])
  const [tagDraft, setTagDraft] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/check-ins', { params: { query: { limit: 1 } } })
      .then((result) => {
        if (!cancelled) setKnown(unwrap(result).tags)
      })
      .catch(() => {
        // The form works without the earlier tags.
      })
    return () => {
      cancelled = true
    }
  }, [])

  function toggleTag(tag: string) {
    setTags((before) => (before.includes(tag) ? before.filter((one) => one !== tag) : [...before, tag].slice(0, MAX_TAGS)))
  }

  function addTag() {
    const tag = tagDraft.trim().replace(/\s+/g, ' ').slice(0, MAX_TAG_CHARS)
    if (tag && !tags.includes(tag)) setTags((before) => [...before, tag].slice(0, MAX_TAGS))
    setTagDraft('')
  }

  function onTagKey(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter' || event.key === ',') {
      event.preventDefault()
      addTag()
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (mood === null || energy === null || busy) return
    const hours = sleepHours.trim() === '' ? null : Number(sleepHours)
    if (hours !== null && !(hours >= 0 && hours <= 24)) {
      setError('Hours of sleep are between 0 and 24.')
      return
    }
    const typed = tagDraft.trim().replace(/\s+/g, ' ').slice(0, MAX_TAG_CHARS)
    setBusy(true)
    setError(null)
    try {
      const saved = unwrap(
        await api.POST('/api/v1/check-ins', {
          body: {
            mood,
            energy,
            sleep_hours: hours,
            sleep_quality: sleepQuality,
            // A tag still in the box counts.
            tags: typed && !tags.includes(typed) ? [...tags, typed].slice(0, MAX_TAGS) : tags,
            note: note.trim() || null,
          },
        }),
      )
      onSaved(saved)
    } catch {
      setError(FAILED)
    } finally {
      setBusy(false)
    }
  }

  const offered = [...tags, ...known.filter((tag) => !tags.includes(tag))].slice(0, 12)
  return (
    <form className="checkin-form" onSubmit={submit} aria-label="Check-in">
      <Scale name="Mood" words={MOOD} value={mood} onChange={setMood} />
      <Scale name="Energy" words={ENERGY} value={energy} onChange={setEnergy} />

      <details className="checkin-more">
        <summary>Sleep, tags, a few words</summary>
        <div className="checkin-more-body">
          <label className="checkin-hours">
            Hours of sleep
            <input
              type="number"
              inputMode="decimal"
              min={0}
              max={24}
              step={0.5}
              value={sleepHours}
              onChange={(event) => setSleepHours(event.target.value)}
            />
          </label>
          <Scale name="Sleep quality" words={SLEEP} value={sleepQuality} onChange={setSleepQuality} />

          <div className="checkin-tags">
            <label htmlFor="checkin-tag">Tags</label>
            {offered.length > 0 && (
              <ul aria-label="Your tags">
                {offered.map((tag) => (
                  <li key={tag}>
                    <button
                      type="button"
                      className={tags.includes(tag) ? 'chip chosen' : 'chip'}
                      aria-pressed={tags.includes(tag)}
                      onClick={() => toggleTag(tag)}
                    >
                      {tag}
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <div className="checkin-tag-row">
              <input
                id="checkin-tag"
                value={tagDraft}
                maxLength={MAX_TAG_CHARS}
                placeholder="Add a tag"
                onChange={(event) => setTagDraft(event.target.value)}
                onKeyDown={onTagKey}
              />
              <button type="button" className="quiet small" onClick={addTag} disabled={!tagDraft.trim()}>
                Add
              </button>
            </div>
          </div>

          <label>
            A few words
            <textarea rows={3} value={note} maxLength={4000} onChange={(event) => setNote(event.target.value)} />
            <span className="checkin-hint">
              A note is read for the atlas like a journal entry, and waits for your review first.
            </span>
          </label>
        </div>
      </details>

      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <button type="submit" disabled={busy || mood === null || energy === null}>
        Save check-in
      </button>
    </form>
  )
}
