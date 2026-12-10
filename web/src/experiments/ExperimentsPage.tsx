import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { api, unwrap, type Experiment, type Watchable } from '../api/client'
import { dateInput, day, fourWeeksFrom, said, stateLine } from './labels'

interface Step {
  id: string
  name: string
  is_hypothesis: boolean
  status_line: string
}

/**
 * Experiments (plan v2 section 9.9): "I'm trying X for four weeks." A title, the
 * question it tests, a signal to watch and dates. The app keeps it and shows the
 * signal over its days. It never says whether an experiment worked.
 */
export default function ExperimentsPage() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const from = params.get('from')
  const [experiments, setExperiments] = useState<Experiment[] | null>(null)
  const [watchable, setWatchable] = useState<Watchable[]>([])
  const [title, setTitle] = useState('')
  const [question, setQuestion] = useState('')
  const [watch, setWatch] = useState('')
  const [startsOn, setStartsOn] = useState(() => dateInput(new Date()))
  const [endsOn, setEndsOn] = useState(() => fourWeeksFrom(dateInput(new Date())))
  // The items an experiment started from a pattern concerns: the pattern's steps.
  const [steps, setSteps] = useState<Step[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/experiments')
      .then((result) => {
        if (cancelled) return
        const listed = unwrap(result)
        setExperiments(listed.experiments)
        setWatchable(listed.watchable)
      })
      .catch(() => !cancelled && setError('Could not load this page.'))
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!from) return
    let cancelled = false
    api
      .GET('/api/v1/patterns/{pattern_id}', { params: { path: { pattern_id: from } } })
      .then((result) => {
        if (cancelled) return
        const seen = new Set<string>()
        setSteps(unwrap(result).steps.filter((step) => !seen.has(step.id) && seen.add(step.id)))
      })
      .catch(() => !cancelled && setError('Could not load that pattern. You can still start an experiment without it.'))
    return () => {
      cancelled = true
    }
  }, [from])

  function startOn(value: string) {
    // The last day follows the first while it is still the four weeks first offered.
    if (endsOn === fourWeeksFrom(startsOn) && value) setEndsOn(fourWeeksFrom(value))
    setStartsOn(value)
  }

  async function add(event: FormEvent) {
    event.preventDefault()
    if (!title.trim()) return
    setBusy(true)
    setError(null)
    try {
      const made = unwrap(
        await api.POST('/api/v1/experiments', {
          body: {
            title,
            question,
            series_key: watch || null,
            starts_on: startsOn,
            ends_on: endsOn,
            linked_node_ids: steps.map((step) => step.id),
          },
        }),
      )
      navigate(`/experiments/${made.id}`)
    } catch (failure) {
      setError(said(failure, 'That did not save.'))
      setBusy(false)
    }
  }

  return (
    <main className="page therapy-page experiments-page">
      <h1>Experiments</h1>
      <p className="lede">
        Something you try for a while, to see what it does. You name it, say what you want to find out, and choose something to
        watch. At the end you say how it went. Nothing here says whether it worked.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {experiments && experiments.length > 0 && (
        <ul className="therapy-list" aria-label="Your experiments">
          {experiments.map((experiment) => (
            <li key={experiment.id} className="therapy-item">
              <p className="med-what">
                <Link to={`/experiments/${experiment.id}`} className="med-name">
                  {experiment.title}
                </Link>
              </p>
              <p className="muted">
                {stateLine(experiment)} · {day(experiment.starts_on)} to {day(experiment.ends_on)}
              </p>
            </li>
          ))}
        </ul>
      )}
      <section aria-labelledby="experiment-new-heading" className="therapy-section">
        <h2 id="experiment-new-heading">{steps.length > 0 ? 'Try something about this pattern' : 'Start one'}</h2>
        <form className="stack med-add" onSubmit={add} aria-label="Start an experiment">
          {steps.length > 0 && (
            <div>
              <p className="muted">It concerns these items from your atlas. Remove any that do not belong.</p>
              <ul className="chips" aria-label="Items this experiment concerns">
                {steps.map((step) => (
                  <li key={step.id} className="chip">
                    {step.name}
                    {step.is_hypothesis && <span className="muted"> · {step.status_line}</span>}{' '}
                    <button
                      type="button"
                      className="quiet small"
                      aria-label={`Remove ${step.name}`}
                      onClick={() => setSteps(steps.filter((other) => other.id !== step.id))}
                    >
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <label>
            What you are trying
            <input
              type="text"
              value={title}
              maxLength={120}
              placeholder="No screens after nine"
              onChange={(event) => setTitle(event.target.value)}
              required
            />
          </label>
          <label>
            What you want to find out
            <textarea value={question} maxLength={600} rows={2} onChange={(event) => setQuestion(event.target.value)} />
          </label>
          <label>
            Something to watch
            <select value={watch} onChange={(event) => setWatch(event.target.value)}>
              <option value="">Nothing</option>
              {watchable.map((choice) => (
                <option key={choice.key} value={choice.key}>
                  {choice.name}
                  {choice.unit ? ` (${choice.unit})` : ''}
                </option>
              ))}
            </select>
          </label>
          <div className="row">
            <label>
              First day
              <input type="date" value={startsOn} onChange={(event) => startOn(event.target.value)} required />
            </label>
            <label>
              Last day
              <input type="date" value={endsOn} min={startsOn} onChange={(event) => setEndsOn(event.target.value)} required />
            </label>
          </div>
          <div className="row">
            <button type="submit" disabled={busy || !title.trim()}>
              Start the experiment
            </button>
          </div>
        </form>
      </section>
    </main>
  )
}
