import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { api, unwrap, type Experiment } from '../api/client'
import { day, said, stateLine } from './labels'
import WatchedChart from './WatchedChart'

/**
 * One experiment: what the owner is trying, what was watched over its days, and at the
 * end how they say it went. That answer becomes a note in the atlas.
 */
export default function ExperimentPage() {
  const { experimentId = '' } = useParams()
  const navigate = useNavigate()
  const [experiment, setExperiment] = useState<Experiment | null>(null)
  const [note, setNote] = useState('')
  const [closing, setClosing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/experiments/{experiment_id}', { params: { path: { experiment_id: experimentId } } })
      .then((result) => !cancelled && setExperiment(unwrap(result)))
      .catch(() => !cancelled && setError('Could not load this experiment.'))
    return () => {
      cancelled = true
    }
  }, [experimentId])

  async function close(event: FormEvent) {
    event.preventDefault()
    if (!experiment) return
    setBusy(true)
    setError(null)
    const written = note.trim()
    try {
      const body = experiment.state === 'closed' ? { outcome: written } : written ? { state: 'closed' as const, outcome: written } : { state: 'closed' as const }
      setExperiment(
        unwrap(await api.PATCH('/api/v1/experiments/{experiment_id}', { params: { path: { experiment_id: experiment.id } }, body })),
      )
      setNote('')
      setClosing(false)
    } catch (failure) {
      setError(said(failure, 'That did not save.'))
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    if (!experiment) return
    if (!window.confirm(`Remove ${experiment.title}? A note you wrote about it stays: it is a source of its own.`)) return
    try {
      const answer = await api.DELETE('/api/v1/experiments/{experiment_id}', { params: { path: { experiment_id: experiment.id } } })
      if (!answer.response.ok) throw new Error('Could not remove it.')
      navigate('/experiments')
    } catch (failure) {
      setError(said(failure, 'Could not remove it.'))
    }
  }

  const running = experiment?.state === 'running'
  const asking = experiment && (experiment.ended || closing || (experiment.state === 'closed' && !experiment.outcome_source_id))
  return (
    <main className="page therapy-page experiments-page">
      <p>
        <Link to="/experiments">All experiments</Link>
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {experiment && (
        <>
          <h1>{experiment.title}</h1>
          <p className="lede">
            {stateLine(experiment)} · {day(experiment.starts_on)} to {day(experiment.ends_on)}
          </p>
          {experiment.question && (
            <section aria-labelledby="experiment-question-heading" className="therapy-section">
              <h2 id="experiment-question-heading">What you wanted to find out</h2>
              <p>{experiment.question}</p>
            </section>
          )}
          {experiment.linked.length > 0 && (
            <section aria-labelledby="experiment-items-heading" className="therapy-section">
              <h2 id="experiment-items-heading">What it concerns</h2>
              <ul className="chips" aria-label="Items this experiment concerns">
                {experiment.linked.map((item) => (
                  <li key={item.id}>
                    <Link className="chip concept-chip" to={`/atlas?node=${item.id}`}>
                      {item.name}
                    </Link>
                    {item.is_hypothesis && <span className="muted"> {item.status_line}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}
          <WatchedChart key={`${experiment.id}-${experiment.series_key}`} experimentId={experiment.id} />
          {experiment.outcome_source_id && (
            <p>
              You said how it went. <Link to={`/sources/${experiment.outcome_source_id}`}>Read your note</Link>
            </p>
          )}
          {asking && (
            <section aria-labelledby="experiment-end-heading" className="therapy-section">
              <h2 id="experiment-end-heading">How did it go?</h2>
              <form className="stack med-add" onSubmit={close} aria-label="How it went">
                <label>
                  In your own words. This becomes a note in your atlas.
                  <textarea value={note} maxLength={20000} rows={5} onChange={(event) => setNote(event.target.value)} />
                </label>
                <div className="row">
                  <button type="submit" disabled={busy || !note.trim()}>
                    {running ? 'Close with this note' : 'Keep this note'}
                  </button>
                  {running && (
                    <button type="submit" className="quiet" disabled={busy || note.trim() !== ''}>
                      Close without a note
                    </button>
                  )}
                </div>
              </form>
            </section>
          )}
          {running && !asking && (
            <p>
              <button type="button" className="quiet small" onClick={() => setClosing(true)}>
                End it early
              </button>
            </p>
          )}
          <p>
            <button type="button" className="quiet small danger" onClick={remove}>
              Remove this experiment
            </button>
          </p>
        </>
      )}
    </main>
  )
}
