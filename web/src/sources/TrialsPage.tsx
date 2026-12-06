import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { api, ApiFailure, unwrap, type Comparison, type Trial } from '../api/client'
import { formatCost, formatSpend } from './labels'
import ModelPicker from './ModelPicker'
import { modelName, type ModelChoice } from './models'

const STATUS: Record<string, string> = {
  queued: 'Waiting',
  running: 'Working',
  succeeded: 'Done',
  failed: 'Failed',
  promoted: 'In use',
}

/** "Opus 5.5 (high) for statements · Sonnet 5.5 (medium) for concepts". */
export function describeModels(models: Record<string, string>): string {
  const part = (slot: string) => {
    const effort = models[`${slot}_effort`]
    return `${modelName(models[slot] ?? '')}${effort ? ` (${effort})` : ''} for ${slot}`
  }
  return `${part('statements')} · ${part('concepts')}`
}

function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? '' : 's'}`
}

function trialName(trial: Trial, index: number): string {
  return trial.label || `Trial ${index + 1}`
}

/** Run one source again with other models, compare what they find and cost, and keep one. */
export default function TrialsPage() {
  const { sourceId = '' } = useParams()
  const navigate = useNavigate()
  const [trials, setTrials] = useState<Trial[] | null>(null)
  const [models, setModels] = useState<ModelChoice>({})
  const [label, setLabel] = useState('')
  const [estimate, setEstimate] = useState<number | null>(null)
  const [picked, setPicked] = useState<string[]>([])
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  const refresh = useCallback(() => setTick((value) => value + 1), [])
  const path = { source_id: sourceId }

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined
    let cancelled = false
    async function load() {
      const result = await api.GET('/api/v1/sources/{source_id}/trials', {
        params: { path: { source_id: sourceId } },
      })
      if (cancelled || !result.data) return
      setTrials(result.data)
      if (result.data.some((trial) => ['queued', 'running'].includes(trial.status))) {
        timer = setTimeout(load, 2000)
      }
    }
    load()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [sourceId, tick])

  // A rough cost for the models picked, from what this source's last extraction used.
  useEffect(() => {
    let cancelled = false
    api
      .POST('/api/v1/sources/{source_id}/trials/estimate', {
        params: { path: { source_id: sourceId } },
        body: { models },
      })
      .then((result) => {
        if (!cancelled) setEstimate(result.data?.cost_usd ?? null)
      })
    return () => {
      cancelled = true
    }
  }, [sourceId, models])

  const [first, second] = picked
  useEffect(() => {
    let cancelled = false
    if (!first || !second) return
    api.GET('/api/v1/trials/compare', { params: { query: { first, second } } }).then((result) => {
      if (!cancelled && result.data) setComparison(result.data)
    })
    return () => {
      cancelled = true
    }
  }, [first, second])

  async function attempt(action: () => Promise<void>) {
    setError(null)
    try {
      await action()
    } catch (failure) {
      setError(failure instanceof ApiFailure || failure instanceof Error ? failure.message : 'Something went wrong.')
    }
  }

  const start = () =>
    attempt(async () => {
      unwrap(
        await api.POST('/api/v1/sources/{source_id}/trials', {
          params: { path },
          body: { models, label: label.trim() || null },
        }),
      )
      setLabel('')
      refresh()
    })

  const remove = (trial: Trial) =>
    attempt(async () => {
      await api.DELETE('/api/v1/trials/{trial_id}', { params: { path: { trial_id: trial.id } } })
      setPicked((ids) => ids.filter((id) => id !== trial.id))
      refresh()
    })

  const promote = (trial: Trial) =>
    attempt(async () => {
      const sure = window.confirm(
        'Use this result for the source? What was found before is replaced by what this trial found. ' +
          'No model is asked again.',
      )
      if (!sure) return
      unwrap(await api.POST('/api/v1/trials/{trial_id}/promote', { params: { path: { trial_id: trial.id } } }))
      navigate(`/sources/${sourceId}`)
    })

  const toggle = (id: string) =>
    setPicked((ids) => (ids.includes(id) ? ids.filter((other) => other !== id) : [...ids, id].slice(-2)))

  // A comparison fetched for another pair is not shown for this one.
  const shown =
    comparison && comparison.first.id === first && comparison.second.id === second ? comparison : null
  const list = trials ?? []
  const nameOf = (id: string) => {
    const index = list.findIndex((trial) => trial.id === id)
    return index >= 0 ? trialName(list[index] as Trial, index) : ''
  }

  return (
    <article className="source-detail trials">
      <header className="source-head">
        <p className="eyebrow">
          <Link to={`/sources/${sourceId}`}>Back to the source</Link>
        </p>
        <h1>Compare models</h1>
        <p className="muted">
          A trial finds statements and concepts in this source again with the models you pick. It reads the same
          transcript every time, and nothing it finds goes into your atlas unless you choose to use it. Each trial is a
          paid run.
        </p>
      </header>

      <section className="card stack" aria-label="New trial">
        <h2>New trial</h2>
        <ModelPicker value={models} onChange={setModels} open />
        <label>
          Name (optional)
          <input value={label} onChange={(e) => setLabel(e.target.value)} maxLength={80} />
        </label>
        <p className="muted" data-testid="trial-estimate">
          {estimate === null
            ? 'No estimate yet: this source has no earlier run to go by.'
            : `${estimate > 0 && estimate < 0.01 ? 'Under $0.01' : `About ${formatCost(estimate)}`}, going by what this source's last run used. A different model reads and writes a different number of tokens, so take it as a guide.`}
        </p>
        <div className="row">
          <button type="button" onClick={start}>
            Start trial
          </button>
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </section>

      {list.length > 0 && (
        <section aria-label="Trials">
          <h2>Trials</h2>
          <p className="muted">
            Tick two to see what each found that the other did not. Running the same models twice shows how much two
            runs differ by themselves.
          </p>
          <ul className="trial-list">
            {list.map((trial, index) => (
              <li key={trial.id} className="card trial" data-testid="trial">
                <label className="inline">
                  <input
                    type="checkbox"
                    checked={picked.includes(trial.id)}
                    disabled={!['succeeded', 'promoted'].includes(trial.status)}
                    onChange={() => toggle(trial.id)}
                  />
                  <strong>{trialName(trial, index)}</strong>
                </label>
                <span className={`status status-${trial.status}`}>
                  {STATUS[trial.status] ?? trial.status}
                  {trial.error ? ` (${trial.error})` : ''}
                </span>
                <p className="trial-models">{describeModels(trial.models)}</p>
                {trial.spend.calls > 0 && <p className="source-meta">{formatSpend(trial.spend)}</p>}
                {['succeeded', 'promoted'].includes(trial.status) && (
                  <p className="source-meta">
                    {plural(trial.counts.statements, 'statement')} · {plural(trial.counts.concepts, 'concept')} (
                    {trial.counts.new_concepts} new, {trial.counts.matched_concepts} already in your atlas) ·{' '}
                    {plural(trial.counts.relationships, 'relationship')}
                  </p>
                )}
                <div className="row">
                  {trial.status === 'succeeded' && (
                    <button type="button" className="quiet" onClick={() => promote(trial)}>
                      Use this result
                    </button>
                  )}
                  <button type="button" className="quiet danger" onClick={() => remove(trial)}>
                    Delete
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {shown && first && second && (
        <section aria-label="Comparison" className="stack">
          <h2>
            {nameOf(first)} and {nameOf(second)}
          </h2>
          <table className="trial-table">
            <thead>
              <tr>
                <th scope="col" />
                <th scope="col">{nameOf(first)}</th>
                <th scope="col">{nameOf(second)}</th>
              </tr>
            </thead>
            <tbody>
              {(
                [
                  ['Cost', (t: Trial) => formatCost(t.spend.cost_usd)],
                  ['Tokens in', (t: Trial) => t.spend.input_tokens + t.spend.cache_read_tokens + t.spend.cache_write_tokens],
                  ['Tokens out', (t: Trial) => t.spend.output_tokens],
                  ['Time', (t: Trial) => `${Math.round(t.stages.reduce((sum, s) => sum + (s.duration_ms ?? 0), 0) / 1000)} s`],
                  ['Statements', (t: Trial) => t.counts.statements],
                  ['Concepts', (t: Trial) => t.counts.concepts],
                  ['New concepts', (t: Trial) => t.counts.new_concepts],
                  ['Relationships', (t: Trial) => t.counts.relationships],
                  ['Dropped by checks', (t: Trial) => Object.values(t.counts.dropped ?? {}).reduce((sum, n) => sum + n, 0)],
                ] as [string, (trial: Trial) => string | number][]
              ).map(([name, value]) => (
                <tr key={name}>
                  <th scope="row">{name}</th>
                  <td>{value(shown.first)}</td>
                  <td>{value(shown.second)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <h3>Statements: {shown.statements.both} found by both</h3>
          <div className="trial-diff">
            {(['only_first', 'only_second'] as const).map((side) => (
              <div key={side}>
                <p className="eyebrow">
                  Only {nameOf(side === 'only_first' ? first : second)} ({shown.statements[side].length})
                </p>
                <ul>
                  {shown.statements[side].map((item, index) => (
                    <li key={index}>
                      {item.text} <span className="muted">“{item.quote}”</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          <h3>Concepts: {shown.concepts.both} found by both</h3>
          <div className="trial-diff">
            {(['only_first', 'only_second'] as const).map((side) => (
              <div key={side}>
                <p className="eyebrow">
                  Only {nameOf(side === 'only_first' ? first : second)} ({shown.concepts[side].length})
                </p>
                <ul>
                  {shown.concepts[side].map((item, index) => (
                    <li key={index}>
                      <strong>{item.name}</strong> <span className="muted">{item.type}</span>
                      {item.description ? ` · ${item.description}` : ''}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>
      )}
    </article>
  )
}
