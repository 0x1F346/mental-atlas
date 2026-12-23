import { useRef, useState, type FormEvent } from 'react'

import { api, unwrap, type Regimen, type Substance } from '../api/client'
import { localToday } from '../therapy/labels'
import { KIND_LABELS, periodLine, scheduleLine, WEEKDAYS } from './labels'

interface Props {
  substances: Substance[]
  regimens: Regimen[]
  onChange: () => void
}

type ScheduleKind = Regimen['schedule']['kind']
type Run = (action: () => Promise<unknown>) => Promise<boolean>

/**
 * What the owner takes and how (plan v2 section 9.6). The dose is whatever they type;
 * nothing reads it. A regimen that has ended is kept below the ones that run.
 */
export default function Regimens({ substances, regimens, onChange }: Props) {
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const running = regimens.filter((regimen) => !regimen.ended_on)
  const ended = regimens.filter((regimen) => regimen.ended_on)

  const run: Run = async (action) => {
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

  const row = (regimen: Regimen) => <RegimenRow key={regimen.id} regimen={regimen} busy={busy} run={run} />

  return (
    <section aria-labelledby="regimens-heading" className="therapy-section">
      <h2 id="regimens-heading">What you take</h2>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {running.length === 0 && <p className="muted">Nothing is on the list.</p>}
      <ul className="therapy-list" aria-label="What you take now">
        {running.map(row)}
      </ul>
      <AddForm substances={substances} busy={busy} run={run} />
      {ended.length > 0 && (
        <details className="therapy-earlier">
          <summary>Earlier ({ended.length})</summary>
          <ul className="therapy-list" aria-label="What you took earlier">
            {ended.map(row)}
          </ul>
        </details>
      )}
    </section>
  )
}

function AddForm({ substances, busy, run }: { substances: Substance[]; busy: boolean; run: Run }) {
  const [name, setName] = useState('')
  const [kind, setKind] = useState<Substance['kind']>('medication')
  const [dose, setDose] = useState('')
  const [scheduleKind, setScheduleKind] = useState<ScheduleKind>('daily')
  const [times, setTimes] = useState(['08:00'])
  const [weekdays, setWeekdays] = useState<number[]>([])
  const [startedOn, setStartedOn] = useState(localToday())
  const [reason, setReason] = useState('')
  const [prescriber, setPrescriber] = useState('')

  // A name made here on a try that then failed. The list is read again only after a
  // save, so without this a second try would make the name again and be refused.
  const made = useRef<Substance | null>(null)

  const typed = name.trim().toLowerCase()
  const known = substances.find((substance) => substance.name.toLowerCase() === typed)
  const scheduled = scheduleKind !== 'as_needed'
  const ready = name.trim() && dose.trim() && startedOn && (!scheduled || times.every(Boolean)) && (scheduleKind !== 'weekly' || weekdays.length > 0)

  async function add(event: FormEvent) {
    event.preventDefault()
    if (!ready) return
    const saved = await run(async () => {
      const before = made.current?.name.toLowerCase() === typed ? made.current : null
      const substance = known ?? before ?? unwrap(await api.POST('/api/v1/substances', { body: { name, kind, form: '', notes: '' } }))
      made.current = substance
      unwrap(
        await api.POST('/api/v1/regimens', {
          body: {
            substance_id: substance.id,
            dose_text: dose,
            schedule: { kind: scheduleKind, times: scheduled ? times : [], weekdays: scheduleKind === 'weekly' ? weekdays : [] },
            started_on: startedOn,
            reason_text: reason,
            prescriber,
          },
        }),
      )
    })
    if (saved) {
      setName('')
      setDose('')
      setReason('')
      setPrescriber('')
    }
  }

  return (
    <form className="stack med-add" onSubmit={add} aria-label="Add something you take">
      <h3 className="therapy-sub">Add something you take</h3>
      <label>
        Name
        <input type="text" list="known-substances" value={name} onChange={(event) => setName(event.target.value)} required />
      </label>
      <datalist id="known-substances">
        {substances.map((substance) => (
          <option key={substance.id} value={substance.name} />
        ))}
      </datalist>
      {!known && (
        <label>
          Kind
          <select value={kind} onChange={(event) => setKind(event.target.value as Substance['kind'])}>
            {(Object.keys(KIND_LABELS) as Substance['kind'][]).map((value) => (
              <option key={value} value={value}>
                {KIND_LABELS[value]}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        Dose, in your own words
        <input type="text" value={dose} onChange={(event) => setDose(event.target.value)} required />
      </label>
      <label>
        How often
        <select value={scheduleKind} onChange={(event) => setScheduleKind(event.target.value as ScheduleKind)}>
          <option value="daily">Every day</option>
          <option value="weekly">On some days of the week</option>
          <option value="as_needed">As needed</option>
        </select>
      </label>
      {scheduleKind === 'weekly' && (
        <fieldset className="med-weekdays">
          <legend>Days</legend>
          {WEEKDAYS.map((label, index) => (
            <label key={label} className="check">
              <input
                type="checkbox"
                checked={weekdays.includes(index)}
                onChange={(event) => setWeekdays(event.target.checked ? [...weekdays, index] : weekdays.filter((day) => day !== index))}
              />
              {label}
            </label>
          ))}
        </fieldset>
      )}
      {scheduled && (
        <fieldset className="med-times">
          <legend>Times of day</legend>
          {times.map((time, index) => (
            <div className="row" key={index}>
              <input
                type="time"
                aria-label={`Time ${index + 1}`}
                value={time}
                onChange={(event) => setTimes(times.map((old, at) => (at === index ? event.target.value : old)))}
                required
              />
              {times.length > 1 && (
                <button type="button" className="quiet small" onClick={() => setTimes(times.filter((_, at) => at !== index))}>
                  Remove time {index + 1}
                </button>
              )}
            </div>
          ))}
          <button type="button" className="quiet small" onClick={() => setTimes([...times, ''])}>
            Add a time
          </button>
        </fieldset>
      )}
      <label>
        Since
        <input type="date" value={startedOn} onChange={(event) => setStartedOn(event.target.value)} required />
      </label>
      <label>
        What it is for (optional)
        <input type="text" value={reason} onChange={(event) => setReason(event.target.value)} />
      </label>
      <label>
        Prescribed by (optional)
        <input type="text" value={prescriber} onChange={(event) => setPrescriber(event.target.value)} />
      </label>
      <div className="row">
        <button type="submit" disabled={busy || !ready}>
          Add to the list
        </button>
      </div>
    </form>
  )
}

function RegimenRow({ regimen, busy, run }: { regimen: Regimen; busy: boolean; run: Run }) {
  const [mode, setMode] = useState<'shown' | 'dose' | 'end'>('shown')
  const [dose, setDose] = useState('')
  const [on, setOn] = useState(localToday())
  const path = { regimen_id: regimen.id }

  async function changeDose(event: FormEvent) {
    event.preventDefault()
    if (!dose.trim() || !on) return
    const saved = await run(async () =>
      unwrap(
        await api.POST('/api/v1/regimens', {
          body: {
            substance_id: regimen.substance_id,
            dose_text: dose,
            schedule: regimen.schedule,
            started_on: on,
            reason_text: regimen.reason_text,
            prescriber: regimen.prescriber,
            replaces: regimen.id,
          },
        }),
      ),
    )
    if (saved) setMode('shown')
  }

  async function end(event: FormEvent) {
    event.preventDefault()
    if (!on) return
    const saved = await run(async () => unwrap(await api.PATCH('/api/v1/regimens/{regimen_id}', { params: { path }, body: { ended_on: on } })))
    if (saved) setMode('shown')
  }

  async function remove() {
    if (!window.confirm('Remove this from the list? What you logged for it goes with it. To keep the history, end it instead.')) return
    await run(async () => {
      const result = await api.DELETE('/api/v1/regimens/{regimen_id}', { params: { path } })
      if (!result.response.ok) throw new Error('Could not remove it.')
    })
  }

  return (
    <li className="therapy-item">
      <p className="med-what">
        <span className="med-name">{regimen.substance_name}</span> <span className="med-dose">{regimen.dose_text}</span>
      </p>
      <p className="muted">
        {KIND_LABELS[regimen.substance_kind]} · {scheduleLine(regimen.schedule)} · {periodLine(regimen)}
      </p>
      {regimen.reason_text && <p className="therapy-notes">{regimen.reason_text}</p>}
      {regimen.prescriber && <p className="muted">Prescribed by {regimen.prescriber}</p>}
      {mode === 'dose' && (
        <form className="stack" onSubmit={changeDose} aria-label={`Change the dose of ${regimen.substance_name}`}>
          <label>
            New dose, in your own words
            <input type="text" value={dose} onChange={(event) => setDose(event.target.value)} required />
          </label>
          <label>
            From
            <input type="date" value={on} onChange={(event) => setOn(event.target.value)} required />
          </label>
          <div className="row">
            <button type="submit" disabled={busy || !dose.trim()}>
              Save the change
            </button>
            <button type="button" className="quiet" onClick={() => setMode('shown')}>
              Cancel
            </button>
          </div>
        </form>
      )}
      {mode === 'end' && (
        <form className="stack" onSubmit={end} aria-label={`End ${regimen.substance_name}`}>
          <label>
            Last day
            <input type="date" value={on} onChange={(event) => setOn(event.target.value)} required />
          </label>
          <div className="row">
            <button type="submit" disabled={busy}>
              End it
            </button>
            <button type="button" className="quiet" onClick={() => setMode('shown')}>
              Cancel
            </button>
          </div>
        </form>
      )}
      {mode === 'shown' && (
        <div className="row therapy-actions">
          {!regimen.ended_on && (
            <>
              <button type="button" className="quiet small" onClick={() => setMode('dose')}>
                Change the dose
              </button>
              <button type="button" className="quiet small" onClick={() => setMode('end')}>
                End
              </button>
            </>
          )}
          <button type="button" className="quiet small danger" disabled={busy} onClick={remove}>
            Remove
          </button>
        </div>
      )}
    </li>
  )
}
