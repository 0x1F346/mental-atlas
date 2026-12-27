import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import { api, unwrap, type Drawn, type ModelChoices, type Source, type Transcript } from '../api/client'
import { Icon } from '../icons'
import {
  formatLongDate,
  formatSpend,
  formatTime,
  isSettled,
  KIND_ICONS,
  KIND_LABELS,
  STAGE_LABELS,
  STATUS_LABELS,
} from './labels'
import { FROM_DONE } from '../shell/trail'
import ModelPicker from './ModelPicker'
import { modelName, overrides, type ModelChoice } from './models'
import Missed from '../review/Missed'
import SessionSummary from './SessionSummary'
import AskedAs from '../questions/AskedAs'
import SourceEdit from './SourceEdit'
import SpeakerCheck from './SpeakerCheck'
import TranscriptView, { type Voice } from './TranscriptView'

const ROLE_LABELS = { self: 'Me', therapist: 'Therapist', other: 'Other' } as const
const TABS = [
  { id: 'transcript', name: 'Transcript' },
  { id: 'summary', name: 'Summary' },
  { id: 'about', name: 'About this source' },
]
const STEP_STATUS: Record<string, string> = { succeeded: 'Done', running: 'Working', failed: 'Failed' }

/** One source (D-171): what was said, what it came to, and in a third place everything about the source itself. */
export default function SourcePage() {
  const { sourceId = '' } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const [source, setSource] = useState<Source | null>(null)
  const [transcript, setTranscript] = useState<Transcript | null>(null)
  // What is in the atlas from this source: quote spans and concepts per line, and counts.
  const [drawn, setDrawn] = useState<Drawn | null>(null)
  const [missing, setMissing] = useState(false)
  // The source whose transcript has been asked for and answered.
  const [read, setRead] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  const refresh = useCallback(() => setTick((value) => value + 1), [])
  // "Extract again" first asks which models to use; null while that is closed.
  const [again, setAgain] = useState<ModelChoice | null>(null)

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined
    let cancelled = false
    async function load() {
      const path = { source_id: sourceId }
      const result = await api.GET('/api/v1/sources/{source_id}', { params: { path } })
      if (cancelled) return
      if (!result.response.ok || !result.data) {
        setMissing(true)
        return
      }
      setSource(result.data)
      // Together, so the lines are drawn once and at their full height.
      const [text, found] = await Promise.all([
        api.GET('/api/v1/sources/{source_id}/transcript', { params: { path } }),
        // Nothing is in the atlas from a source until it is ready.
        result.data.status === 'ready' ? api.GET('/api/v1/sources/{source_id}/drawn', { params: { path } }) : null,
      ])
      if (cancelled) return
      if (text.data) setTranscript(text.data)
      setDrawn(found?.data ?? null)
      setRead(sourceId)
      if (!isSettled(result.data.status)) timer = setTimeout(load, 1500)
    }
    load()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [sourceId, tick])

  // A link to a quote names its line, and the quote in it: a line can be longer than the screen.
  const target = location.hash.replace('#', '')
  const [params] = useSearchParams()
  const quote = params.get('quote')
  const ready = read === sourceId
  const voiceName = useMemo(() => {
    const byId = new Map((transcript?.speakers ?? []).map((speaker, index) => [speaker.id, { speaker, index }]))
    return (id: string): Voice => {
      const entry = byId.get(id)
      const role = entry?.speaker.role
      return { role: role ?? 'other', name: role ? ROLE_LABELS[role] : `Voice ${(entry?.index ?? 0) + 1}` }
    }
  }, [transcript])

  async function openAgain() {
    if (!source) return
    // Start from what this source last ran with, shown as its differences from the defaults.
    const choices = (await api.GET('/api/v1/model-choices')).data as ModelChoices | undefined
    setAgain(overrides(source.models ?? {}, choices?.defaults ?? {}))
  }

  async function extractAgain() {
    unwrap(
      await api.POST('/api/v1/sources/{source_id}/reprocess', {
        params: { path: { source_id: sourceId } },
        body: { stage: 'statements', models: again ?? {} },
      }),
    )
    setAgain(null)
    refresh()
  }

  async function remove() {
    if (!window.confirm('Retract this source and everything derived from it?')) return
    await api.DELETE('/api/v1/sources/{source_id}', { params: { path: { source_id: sourceId } } })
    navigate('/sources', { state: FROM_DONE })
  }

  if (missing) {
    return (
      <main className="page source-page">
        <p>No such source.</p>
        <Link to="/sources">All sources</Link>
      </main>
    )
  }
  // On the way to a line, the top of the page is not shown first.
  if (!source || (target && !ready)) return <main className="page source-page" aria-busy="true" />

  const speakers = transcript?.speakers ?? []
  // Test data has generated voices; there is nothing to listen to or swap.
  const hasVoices = speakers.length > 1 && source.kind !== 'test_data'
  const stages = source.stages ?? []
  const hasSummary = source.kind === 'therapy_session' && source.status === 'ready'
  const canRepeat = ['ready', 'failed', 'needs_review'].includes(source.status) && speakers.length > 0
  const tabs = TABS.filter((tab) => tab.id !== 'summary' || hasSummary)
  const tab = tabs.find((one) => one.id === params.get('tab'))?.id ?? 'transcript'
  function openTab(id: string) {
    const next = new URLSearchParams(params)
    if (id === 'transcript') next.delete('tab')
    else next.set('tab', id)
    // The line that was opened stays the one that was opened.
    navigate({ search: next.toString(), hash: location.hash }, { replace: true })
  }
  const steps = (
    <ol className="steps">
      {stages.map((stage) => (
        <li key={stage.stage} className={`step step-${stage.status}`}>
          <span className="step-mark" aria-hidden="true">
            {stage.status === 'succeeded' && <Icon name="supports" size={14} />}
          </span>
          <span>
            {STAGE_LABELS[stage.stage] ?? stage.stage}
            <span className="step-status">
              {STEP_STATUS[stage.status] ?? stage.status}
              {stage.error ? ` (${stage.error})` : ''}
            </span>
            {stage.models && stage.models.length > 0 && (
              <span className="step-status step-model">
                {stage.models.map(modelName).join(', ')}
                {stage.effort ? `, ${stage.effort} effort` : ''}
              </span>
            )}
            {stage.spend && stage.spend.calls > 0 && (
              <span className="step-status step-cost">{formatSpend(stage.spend)}</span>
            )}
          </span>
        </li>
      ))}
    </ol>
  )

  return (
    <main className="page source-page">
      <Link to="/sources" className="source-back">
        <Icon name="back" size={15} />
        All sources
      </Link>
      <header className="source-head">
        <p className="eyebrow eyebrow-icon">
          <Icon name={KIND_ICONS[source.kind]} size={14} />
          {KIND_LABELS[source.kind]}
        </p>
        <h1>{source.title}</h1>
        {source.question && <AskedAs question={source.question} />}
        <p className="source-meta">
          <span>
            {formatLongDate(source.occurred_at)}
            {source.duration_ms ? ` · ${formatTime(source.duration_ms)}` : ''}
          </span>
          <span className={`status status-${source.status}`} data-testid="source-status">
            {STATUS_LABELS[source.status]}
          </span>
          {source.status === 'ready' && <Link to="/atlas">Open the atlas</Link>}
        </p>
      </header>

      {/* What it needs from the owner, or how far it has come, is said before anything else. */}
      {source.status === 'needs_speaker_check' && (
        <SpeakerCheck source={source} speakers={speakers} required onDone={refresh} />
      )}
      {source.status === 'needs_review' && (
        <section className="card stack speaker-check" aria-label="Review what was found">
          <h2>Review what was found</h2>
          <p>Extraction has finished. Nothing from this source is in your atlas until you review it and commit.</p>
          <Link to={`/review/${source.id}`} className="button-link">
            Open the review
          </Link>
        </section>
      )}
      {source.status !== 'ready' && stages.length > 0 && (
        <section aria-label="Processing steps">
          {steps}
          {source.bulk && source.status === 'extracting' && (
            <p className="muted">
              Extracted in bulk, at half the price. The answers come back in batches and can take up to a day.
            </p>
          )}
        </section>
      )}

      <div className="source-tabs" role="tablist" aria-label="This source">
        {tabs.map((one) => (
          <button
            key={one.id}
            type="button"
            role="tab"
            id={`tab-${one.id}`}
            aria-selected={one.id === tab}
            aria-controls={`panel-${one.id}`}
            tabIndex={one.id === tab ? 0 : -1}
            onClick={() => openTab(one.id)}
            onKeyDown={(event) => {
              const by = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
              if (!by) return
              const to = tabs[(tabs.indexOf(one) + by + tabs.length) % tabs.length]
              if (!to) return
              openTab(to.id)
              document.getElementById(`tab-${to.id}`)?.focus()
            }}
          >
            {one.name}
          </button>
        ))}
      </div>

      {/* Kept under the other tabs, so a recording plays on and the place in it is not lost. */}
      <div role="tabpanel" id="panel-transcript" aria-labelledby="tab-transcript" hidden={tab !== 'transcript'}>
        {transcript && transcript.segments.length > 0 ? (
          <TranscriptView
            source={source}
            transcript={transcript}
            drawn={drawn}
            voiceName={voiceName}
            target={target}
            quote={quote}
            visit={`${target} ${quote ?? ''}`}
          />
        ) : (
          read === sourceId && <p className="muted">There is no transcript yet.</p>
        )}
      </div>
      {hasSummary && (
        <div role="tabpanel" id="panel-summary" aria-labelledby="tab-summary" hidden={tab !== 'summary'}>
          <SessionSummary sourceId={source.id} />
        </div>
      )}
      <div role="tabpanel" id="panel-about" aria-labelledby="tab-about" hidden={tab !== 'about'} className="source-about">
        <section aria-labelledby="about-what">
          <h2 id="about-what">Title and date</h2>
          <p className="muted">
            {source.title}, {formatLongDate(source.occurred_at)}
          </p>
          <SourceEdit source={source} onDone={refresh} />
        </section>
        {speakers.length > 0 && (
          <section aria-labelledby="about-who">
            <h2 id="about-who">Who speaks</h2>
            <div className="row source-chips">
              {speakers.map((speaker) => {
                const voice = voiceName(speaker.id)
                return (
                  <span key={speaker.id} className={`voice-chip speaker speaker-${voice.role}`}>
                    {voice.name}
                  </span>
                )
              })}
            </div>
            {hasVoices && source.status !== 'needs_speaker_check' && isSettled(source.status) && (
              <SpeakerCheck source={source} speakers={speakers} required={false} onDone={refresh} />
            )}
          </section>
        )}
        {source.status === 'ready' && <Missed sourceId={source.id} />}
        {source.status === 'ready' && stages.length > 0 && (
          <section aria-label="Processing steps">
            <details className="steps-details">
              <summary>How it was processed</summary>
              {steps}
            </details>
          </section>
        )}
        {source.total_spend && source.total_spend.calls > 0 && (
          <p className="muted source-cost" data-testid="source-cost">
            Estimated cost so far, every attempt included: {formatSpend(source.total_spend)}
            {source.trial_spend && source.trial_spend.calls > 0
              ? `. Of that, model comparisons: ${formatSpend(source.trial_spend)}`
              : ''}
          </p>
        )}
        {canRepeat && (
          <section aria-label="Extract again">
            <h2>Extract again</h2>
            <p className="muted">
              Statements and concepts are found again from the transcript, and what was found before is replaced. This
              is a paid run.
            </p>
            {again !== null && <ModelPicker value={again} onChange={setAgain} open />}
            <div className="row source-actions">
              {again === null ? (
                <button type="button" className="quiet" onClick={openAgain}>
                  Extract again
                </button>
              ) : (
                <>
                  <button type="button" onClick={extractAgain}>
                    Extract again with these models
                  </button>
                  <button type="button" className="quiet" onClick={() => setAgain(null)}>
                    Cancel
                  </button>
                </>
              )}
              <Link to={`/sources/${source.id}/trials`} className="quiet-link">
                Compare models
              </Link>
            </div>
          </section>
        )}
        <section aria-labelledby="about-retract">
          <h2 id="about-retract">Take it back</h2>
          <p className="muted">Everything the atlas has only from this source goes with it.</p>
          <button type="button" className="quiet danger" onClick={remove}>
            Retract this source
          </button>
        </section>
      </div>
    </main>
  )
}
