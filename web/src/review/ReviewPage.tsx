import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import {
  api,
  ApiFailure,
  unwrap,
  type ReviewConcept,
  type ReviewQuote,
  type ReviewRelationship,
  type ReviewStatement,
  type ReviewWindow,
} from '../api/client'
import {
  CORE_NODE_TYPES,
  LIFE_AREA_LABELS,
  LIFE_AREAS,
  NODE_KINDS,
  RELATIONSHIP_TYPES,
  STATEMENT_KINDS,
  type NodeType,
} from '../api/generated/vocabulary'
import { Icon, typeIcon } from '../icons'
import { TYPE_LABELS } from '../map/appearance'
import { LABEL_NAMES, labelValue, ownerFields } from '../map/labels'
import { namesToShow, relationshipOf } from '../map/people'
import StatusLine from '../map/StatusLine'
import { formatDate, KIND_LABELS } from '../sources/labels'
import AskedAs from '../questions/AskedAs'
import Pager from '../shell/Pager'
import { FROM_DONE } from '../shell/trail'
import ChangeCard from './ChangeCard'
import { Actions, DecisionBadge, type Decide, type DecisionBody } from './decide'
import Missed from './Missed'
import { NoteContext, type SaveNote } from './Note'
import { REASON_LABELS, SPEAKERS, VERDICT_LABELS, relationshipLabel } from './labels'
import { left, nextPlace, onPage, pagesOf, stepsOf, type BulkGroup, type Place } from './steps'

/**
 * The review window: what a source proposes, one kind of thing at a time and a page of it
 * at a time (D-169), decided and then committed. Where the owner is stands in the address,
 * so leaving and coming back returns to the same page.
 */
export default function ReviewPage() {
  const { sourceId = '' } = useParams()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const then = params.get('then')
  // Where the review opens when the address does not say: the first page with something to decide.
  const [opened, setOpened] = useState<Place | null>(null)
  const items = useRef<HTMLElement>(null)
  const [doc, setDoc] = useState<ReviewWindow | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const path = { source_id: sourceId }

  useEffect(() => {
    api
      .GET('/api/v1/sources/{source_id}/review', { params: { path: { source_id: sourceId } } })
      .then((result) => {
        const loaded = unwrap(result)
        setDoc(loaded)
        setOpened(nextPlace(stepsOf(loaded), null))
      })
      .catch((failure: unknown) =>
        setError(failure instanceof ApiFailure ? failure.message : 'Could not load the review.'),
      )
  }, [sourceId])

  // One decision at a time, in the order they were made. Each answer is the whole
  // window: with two on their way, the older answer could land last and be the one shown.
  const sending = useRef<Promise<unknown>>(Promise.resolve())
  const send = useCallback((action: () => Promise<ReviewWindow>) => {
    const sent = sending.current.then(async () => setDoc(await action()))
    // A decision that failed is reported where it was made; the next one still goes.
    sending.current = sent.catch(() => undefined)
    return sent
  }, [])
  const decide: Decide = useCallback(
    (key, body) =>
      send(async () =>
        unwrap(
          await api.PUT('/api/v1/sources/{source_id}/review/items/{item_key}', {
            params: { path: { source_id: sourceId, item_key: key } },
            body: { as_new: false, confirm: false, ...body },
          }),
        ),
      ),
    [sourceId, send],
  )
  const saveNote: SaveNote = useCallback(
    (key, text) =>
      send(async () =>
        unwrap(
          await api.PUT('/api/v1/sources/{source_id}/review/notes', {
            params: { path: { source_id: sourceId } },
            body: { key, text },
          }),
        ),
      ),
    [sourceId, send],
  )

  function goTo(place: Place) {
    const next = new URLSearchParams(params)
    next.set('step', place.step)
    next.set('page', String(place.page + 1))
    setParams(next, { replace: true })
    // A new page is read from its top, by eye and by a screen reader.
    items.current?.closest('.over')?.scrollTo?.({ top: 0 })
    items.current?.focus({ preventScroll: true })
  }

  /** Approve what is still undecided under one heading, or only what is on this page of it. */
  async function bulk(group: BulkGroup, more: { nodeType?: NodeType; keys?: string[] } = {}) {
    setBusy(true)
    setError(null)
    try {
      // Decisions still on their way go first: an older answer would undo this one on the screen.
      await sending.current
      const result = await api.POST('/api/v1/sources/{source_id}/review/bulk', {
        params: { path },
        body: { group, node_type: more.nodeType ?? null, keys: more.keys ?? null },
      })
      const after = unwrap(result)
      setDoc(after)
      return after
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : 'Could not save the decisions.')
      return null
    } finally {
      setBusy(false)
    }
  }

  async function commit() {
    setBusy(true)
    setError(null)
    try {
      unwrap(await api.POST('/api/v1/sources/{source_id}/review/commit', { params: { path } }))
      // From the first meeting the way leads on to the map, which waits for the commit.
      navigate(then === 'atlas' ? `/atlas?arriving=${sourceId}` : `/sources/${sourceId}`, { state: FROM_DONE })
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : 'Could not commit.')
      setBusy(false)
    }
  }

  if (!doc) {
    return (
      <main className="page">
        {error ? (
          <p role="alert" className="error">
            {error} <Link to={`/sources/${sourceId}`}>Open the source</Link>
          </p>
        ) : (
          <p aria-busy="true" className="muted">
            Loading…
          </p>
        )}
      </main>
    )
  }

  const newLeft = [...doc.concepts, ...doc.unsorted, ...doc.relationships].some((item) => !item.decision)
  const names = new Map<string, string>()
  for (const c of [...doc.concepts, ...doc.unsorted]) names.set(c.key, c.name)
  for (const r of doc.relationships) names.set(r.key, relationshipLabel(r))

  const steps = stepsOf(doc)
  const step = steps.find((one) => one.id === (params.get('step') ?? opened?.step)) ?? steps[0]
  const pages = step ? pagesOf(step) : 1
  const asked = params.has('step') ? Number(params.get('page') ?? 1) - 1 : (opened?.page ?? 0)
  const page = Math.min(Math.max(Number.isInteger(asked) ? asked : 0, 0), pages - 1)
  const shown = step ? onPage(step.items, page) : []
  const keys = new Set(shown.map((item) => item.key))
  const here = <T extends { key: string }>(all: readonly T[]) => all.filter((item) => keys.has(item.key))
  const undecided = left(shown)
  const at = step ? { step: step.id, page } : null
  const next = nextPlace(steps, at)
  const nothing = doc.total === 0 && doc.statements.length === 0
  const loose = doc.can_commit ? left(steps.find((one) => one.id === 'connections')?.items ?? []) : 0
  const elsewhere = next && !(next.step === at?.step && next.page === at.page) ? next : null
  const nextTitle = steps.find((one) => one.id === elsewhere?.step)?.title

  async function approvePage() {
    if (!step) return
    const after = await bulk(step.group, {
      nodeType: step.nodeType,
      keys: shown.filter((item) => !item.decided).map((item) => item.key),
    })
    const onward = after && nextPlace(stepsOf(after), at)
    if (onward) goTo(onward)
  }

  return (
    <NoteContext.Provider value={saveNote}>
      <main className="page review-page">
        <header className="review-head">
          <p className="eyebrow">
            Review · {KIND_LABELS[doc.source.kind]} · {formatDate(doc.source.occurred_at)}
          </p>
          <h1>{doc.source.title}</h1>
          {doc.source.question && <AskedAs question={doc.source.question} />}
          <p className="lede">
            {nothing
              ? 'Nothing was found in this for your atlas. There is nothing to decide.'
              : 'Nothing from this source is in your atlas yet. Go through it a page at a time, in any order. Approving a rune approves the words behind it. Your decisions are kept when you leave.'}
          </p>
        </header>

        {/* Nothing to decide: one press puts it away (D-141). */}
        {nothing ? (
          <div className="review-bar" role="status">
            <button type="button" disabled={busy} onClick={commit}>
              Put it away
            </button>
          </div>
        ) : (
          <div className="review-bar">
            <span className="review-progress" role="status">
              {doc.decided} of {doc.total} decided
              <progress value={doc.decided} max={doc.total} aria-hidden="true" />
            </span>
            <button type="button" className="quiet small" disabled={busy || !newLeft} onClick={() => bulk('all')}>
              {doc.changes.length > 0 ? 'Approve all that is new' : 'Approve all remaining'}
            </button>
            <button type="button" disabled={busy || !doc.can_commit} onClick={commit}>
              Commit to the atlas
            </button>
            {loose > 0 && (
              <p className="muted review-loose">
                {loose === 1 ? '1 connection is' : `${loose} connections are`} not decided. If you commit now,{' '}
                {loose === 1 ? 'it is' : 'they are'} added as proposed.
              </p>
            )}
          </div>
        )}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}

        {doc.unmatched.length > 0 && (
          <details className="card review-unmatched">
            <summary>
              {doc.unmatched.length === 1
                ? '1 earlier decision matches nothing now'
                : `${doc.unmatched.length} earlier decisions match nothing now`}
            </summary>
            <p className="muted">This source was extracted again. These decisions found no item to apply to.</p>
            <ul>
              {doc.unmatched.map((u, index) => (
                <li key={index}>
                  {VERDICT_LABELS[u.verdict]}: {u.label}
                  {u.reason ? ` (${REASON_LABELS[u.reason]})` : ''} · {formatDate(u.decided_at)}
                </li>
              ))}
            </ul>
          </details>
        )}

        {step && (
          <div className="review-body">
            <nav className="review-steps" aria-label="What there is to review">
              <ul>
                {steps.map((one) => {
                  const waiting = left(one.items)
                  return (
                    <li key={one.id}>
                      <button
                        type="button"
                        aria-current={one.id === step.id ? 'step' : undefined}
                        // Opened at the first page of it that still wants a decision.
                        onClick={() => goTo(nextPlace([{ ...one, optional: false }], null) ?? { step: one.id, page: 0 })}
                      >
                        <span>{one.title}</span>
                        {one.optional ? (
                          <span className="muted">optional</span>
                        ) : waiting === 0 ? (
                          <span className="review-step-done">
                            <Icon name="supports" size={13} />
                            <span className="visually-hidden">all decided</span>
                          </span>
                        ) : (
                          <span className="review-step-left">
                            {waiting}
                            <span className="visually-hidden"> to decide</span>
                          </span>
                        )}
                      </button>
                    </li>
                  )
                })}
              </ul>
            </nav>

            <section className="review-step" aria-label={step.title} ref={items} tabIndex={-1}>
              <div className="review-step-head">
                <h2>
                  {step.title} <span className="muted">({step.items.length})</span>
                </h2>
                <Pager page={page} pages={pages} of={step.title.toLowerCase()} onPage={(to) => goTo({ step: step.id, page: to })} />
                {pages > 1 && !step.optional && left(step.items) > 0 && (
                  <button
                    type="button"
                    className="linklike"
                    disabled={busy}
                    onClick={() => bulk(step.group, { nodeType: step.nodeType })}
                  >
                    Approve all {step.title.toLowerCase()}
                  </button>
                )}
              </div>
              {step.says && <p className="muted">{step.says}</p>}
              <div className="review-items">
                {here(doc.changes).map((c) => (
                  <ChangeCard key={c.key} change={c} decide={decide} />
                ))}
                {[...here(doc.concepts), ...here(doc.unsorted)].map((c) => (
                  <ConceptCard key={c.key} concept={c} decide={decide} names={names} />
                ))}
                {here(doc.relationships).map((r) => (
                  <RelationshipCard key={r.key} relationship={r} decide={decide} />
                ))}
                {here(doc.statements).map((s) => (
                  <StatementCard key={s.key} statement={s} decide={decide} names={names} />
                ))}
              </div>
              <div className="review-foot">
                {undecided > 0 && !step.optional ? (
                  <button type="button" disabled={busy} onClick={approvePage}>
                    {undecided === shown.length ? `Approve these ${undecided}` : `Approve the other ${undecided}`}
                    {elsewhere ? ' and go on' : ''}
                  </button>
                ) : elsewhere ? (
                  <button type="button" onClick={() => goTo(elsewhere)}>
                    {elsewhere.step === step.id ? 'Next page' : `On to ${nextTitle?.toLowerCase()}`}
                  </button>
                ) : (
                  <p className="muted">
                    {doc.can_commit ? 'Everything is decided. Commit it when you are ready.' : 'Nothing to decide here.'}
                  </p>
                )}
                <Pager page={page} pages={pages} of={step.title.toLowerCase()} onPage={(to) => goTo({ step: step.id, page: to })} />
              </div>
            </section>
          </div>
        )}
        <Missed sourceId={sourceId} />
      </main>
    </NoteContext.Provider>
  )
}

/** The words something rests on. On a rune, each can be taken out of it (D-188). */
function Quotes({ quotes, goesTo, onLeave }: {
  quotes: ReviewQuote[]
  /** The rune of its own that some of these words go to instead. */
  goesTo?: (key: string) => string | undefined
  onLeave?: (key: string, out: boolean) => void
}) {
  return (
    <ul className="quotes review-quotes">
      {quotes.map((q, index) => (
        <li key={`${q.statement_key}-${index}`} className="review-quote">
          <span className={`speaker speaker-${q.speaker_role}`}>{SPEAKERS[q.speaker_role]}</span>
          {q.stance === 'contradicts' && <span className="tag">Contradicts</span>}
          {q.basis === 'implied' && <span className="tag basis-implied">Implied</span>}
          {/* Words behind a rune made its own go with it, whatever was said of them here. */}
          {q.left_out && !goesTo?.(q.statement_key) && <span className="tag">Not in this rune</span>}
          {goesTo?.(q.statement_key) && <span className="tag">Goes to “{goesTo(q.statement_key)}”</span>}
          {onLeave && !goesTo?.(q.statement_key) && (
            <button
              type="button"
              className="linklike review-leave"
              aria-label={`${q.left_out ? 'Put back' : 'Not this one'}: ${q.quote}`}
              onClick={() => onLeave(q.statement_key, !q.left_out)}
            >
              {q.left_out ? 'Put back' : 'Not this one'}
            </button>
          )}
          <blockquote>{q.quote}</blockquote>
        </li>
      ))}
    </ul>
  )
}

type Folded = ReviewConcept['folded'][number]

/** What else was said that the pipeline took to be this rune, each with a way out of it. */
function AlsoSaidAs({ folded, type, canOwn, onOwn }: {
  folded: Folded[]
  type: NodeType
  /** Whether the rune would still have words behind it without this one. */
  canOwn: (one: Folded) => boolean
  onOwn?: (key: string, own: boolean) => void
}) {
  return (
    <div className="review-folded">
      <p className="filter-label">Also said as</p>
      <ul>
        {folded.map((f) => (
          <li key={f.key}>
            <span>
              {f.name}
              {f.type !== type && <span className="muted"> · {TYPE_LABELS[f.type].toLowerCase()}</span>}
            </span>
            {f.made_own && <span className="tag">Its own rune</span>}
            {onOwn && (f.made_own || canOwn(f)) && (
              <button
                type="button"
                className="linklike"
                aria-label={`${f.made_own ? 'Put back' : 'Make its own rune'}: ${f.name}`}
                onClick={() => onOwn(f.key, !f.made_own)}
              >
                {f.made_own ? 'Put back' : 'Make its own rune'}
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** What the reader thought about an event, shown as a question until the owner answers. */
function TurningPoint({ said, answer, onAnswer }: { said: boolean; answer: string; onAnswer?: (answer: string) => void }) {
  if (answer) {
    return <p className="review-asks">{answer === 'turning_point' ? 'You said this was a turning point.' : 'You said this was not a turning point.'}</p>
  }
  return (
    <div className="review-turning row">
      <p className="review-asks">
        {said ? 'Read as a turning point, from your own words. Was it one?' : 'This may have been a turning point for you. Was it one?'}
      </p>
      {onAnswer && (
        <>
          <button type="button" className="small quiet" onClick={() => onAnswer('turning_point')}>
            It was
          </button>
          <button type="button" className="small quiet" onClick={() => onAnswer('not_a_turning_point')}>
            It was not
          </button>
        </>
      )}
    </div>
  )
}

function ConceptCard({ concept: c, decide, names }: { concept: ReviewConcept; decide: Decide; names: Map<string, string> }) {
  const [editing, setEditing] = useState(false)
  const editable = c.is_new || c.decision?.as_new === true
  const needed = c.needed_by.length
  const relationship = relationshipOf(c.attributes)
  const foldedNames = new Set(c.folded.map((f) => f.name.toLowerCase()))
  const otherNames = namesToShow(c.aliases, relationship).filter((name) => !foldedNames.has(name.toLowerCase()))
  const [error, setError] = useState<string | null>(null)
  const refused = c.decision?.verdict === 'rejected'

  /** Say what does not belong here. The whole list goes each time; an empty one puts it all back. */
  async function regroup(change: { left_out?: string[]; made_own?: string[] }) {
    setError(null)
    try {
      await decide(c.key, { verdict: 'edited', edited: change, as_new: c.decision?.as_new ?? false })
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : 'Could not save that.')
    }
  }
  /** Whether life went another way after this is the owner's to say (D-192). */
  async function sayTurningPoint(answer: string) {
    setError(null)
    try {
      const edited = { attributes: { ...c.attributes, turning_point: answer } }
      await decide(c.key, { verdict: 'edited', edited, as_new: c.decision?.as_new ?? false })
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : 'Could not save that.')
    }
  }
  const without = (all: string[], key: string, on: boolean) => (on ? [...all, key] : all.filter((one) => one !== key))
  const leftOut = c.quotes.filter((q) => q.left_out).map((q) => q.statement_key)
  const own = c.folded.filter((f) => f.made_own)
  const goesTo = (key: string) =>
    c.folded.some((f) => !f.made_own && f.statement_keys.includes(key))
      ? undefined
      : own.find((f) => f.statement_keys.includes(key))?.name

  return (
    <article className={`review-item${c.decision ? ` decided-${c.decision.verdict}` : ''}`} aria-label={c.name}>
      <div className="review-item-head">
        <span className="kind">
          <Icon name={typeIcon(c.type)} size={15} /> {TYPE_LABELS[c.type]}
          {c.kind ? ` · ${c.kind.replace(/_/g, ' ')}` : ''}
          {relationship ? ` · ${relationship}` : ''} · {LIFE_AREA_LABELS[c.life_area]}
        </span>
        <DecisionBadge decision={c.decision} />
      </div>
      <h4>{c.name}</h4>
      {otherNames.length > 0 && <p className="muted">Also called {otherNames.join(', ')}</p>}
      {c.description && <p className="description">{c.description}</p>}
      {c.type === 'event' && typeof c.attributes.life_turned === 'string' && (
        <TurningPoint
          said={c.attributes.life_turned === 'said'}
          answer={typeof c.attributes.turning_point === 'string' ? c.attributes.turning_point : ''}
          onAnswer={editable && !refused ? (answer) => void sayTurningPoint(answer) : undefined}
        />
      )}
      {!c.is_new && (
        <p className="review-asks">
          {c.joins?.name === c.name
            ? `Is this the same as “${c.name}”, which is already in your atlas?`
            : `Here it was called “${c.name}”. Is it the same as “${c.joins?.name}”, which is already in your atlas?`}
        </p>
      )}
      <p className="row review-match">
        {c.is_new && <span className="tag">New</span>}
        {c.removed_on && (
          <span className="tag hypothesis" role="note">
            You removed this on {formatDate(c.removed_on)}
          </span>
        )}
      </p>
      <StatusLine status={c.status} line={c.status_line} hypothesis={c.is_hypothesis} />
      <Quotes
        quotes={c.quotes}
        goesTo={goesTo}
        onLeave={
          refused || c.quotes.length < 2
            ? undefined
            : (key, out) => regroup({ left_out: without(leftOut, key, out).map((one) => one.replace(/^statement:/, '')) })
        }
      />
      {c.folded.length > 0 && (
        <AlsoSaidAs
          folded={c.folded}
          type={c.type}
          canOwn={(one) => c.quotes.some((q) => !q.left_out && !one.statement_keys.includes(q.statement_key))}
          onOwn={refused ? undefined : (key, on) => regroup({ made_own: without(own.map((f) => f.key), key, on) })}
        />
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {c.type === 'person' && c.is_new && !c.decision && <WhoIsThis concept={c} decide={decide} />}
      <Actions
        itemKey={c.key}
        label={c.name}
        decide={decide}
        note={c.note}
        does={
          c.is_new
            ? 'Approve: it becomes a new rune, with these words behind it.'
            : `Same as “${c.joins?.name}”: these words are added to that rune. Make new rune: it gets a rune of its own.`
        }
        approve={c.is_new ? undefined : `Same as “${c.joins?.name}”`}
        onEdit={editable ? () => setEditing(!editing) : undefined}
        rejectWarning={
          needed ? `This also rejects ${needed} connection${needed === 1 ? '' : 's'}: ${c.needed_by.map((k) => names.get(k)).join('; ')}.` : undefined
        }
        canBeNew={!c.is_new}
      />
      {editing && <ConceptEditor concept={c} decide={decide} close={() => setEditing(false)} />}
    </article>
  )
}

/** A new person: the owner says who they are, in a few fields, before deciding. */
function WhoIsThis({ concept: c, decide }: { concept: ReviewConcept; decide: Decide }) {
  const [name, setName] = useState(c.name)
  const [relationship, setRelationship] = useState(relationshipOf(c.attributes) ?? '')
  const [labels, setLabels] = useState<Record<string, string>>({})
  const { error, save } = useEditor(decide, c.key, () => undefined)

  function answer(): Record<string, unknown> {
    const out: Record<string, unknown> = {}
    const used = name.trim()
    if (used && used !== c.name) {
      out.name = used
      // The name it was found under stays, so later sources still match it.
      out.aliases = [...new Set([...c.aliases, c.name])].filter((alias) => alias !== used)
    }
    const set = Object.entries(labels).filter(([, value]) => value)
    if (relationship.trim() !== (relationshipOf(c.attributes) ?? '') || set.length > 0) {
      const attributes: Record<string, unknown> = { ...c.attributes, ...Object.fromEntries(set) }
      if (relationship.trim()) attributes.relationship_to_owner = relationship.trim()
      else delete attributes.relationship_to_owner
      out.attributes = attributes
    }
    return out
  }

  return (
    <form
      className="review-editor who-is-this stack"
      aria-label={`Who is ${c.name}?`}
      onSubmit={(event) => {
        event.preventDefault()
        void save(answer())
      }}
    >
      <p className="filter-label">Who is this?</p>
      <div className="row">
        <label>
          The name you use
          <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} />
        </label>
        <label>
          Who they are to you
          <input
            value={relationship}
            onChange={(e) => setRelationship(e.target.value)}
            placeholder="father, manager, friend"
            maxLength={200}
          />
        </label>
        {Object.entries(ownerFields('person')).map(([field, values]) => (
          <label key={field}>
            {LABEL_NAMES[field] ?? field}
            <select value={labels[field] ?? ''} onChange={(e) => setLabels({ ...labels, [field]: e.target.value })}>
              <option value="">Not set</option>
              {values.map((value) => (
                <option key={value} value={value}>
                  {labelValue(value)}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <div className="row">
        <button type="submit" className="small">
          Save who this is
        </button>
        <span className="muted">Or leave it and decide below.</span>
      </div>
    </form>
  )
}

function useEditor(decide: Decide, key: string, close: () => void, extra: Partial<DecisionBody> = {}) {
  const [error, setError] = useState<string | null>(null)
  const [confirmKeys, setConfirmKeys] = useState<string[]>([])
  async function save(edited: Record<string, unknown>, confirm = false) {
    setError(null)
    if (Object.keys(edited).length === 0) {
      close()
      return
    }
    try {
      await decide(key, { verdict: 'edited', edited, confirm, ...extra })
      close()
    } catch (failure) {
      if (failure instanceof ApiFailure && failure.code === 'relationships_would_go') setConfirmKeys(failure.keys)
      setError(failure instanceof ApiFailure ? failure.message : 'Could not save the edit.')
    }
  }
  return { error, confirmKeys, save }
}

function ConceptEditor({ concept: c, decide, close }: { concept: ReviewConcept; decide: Decide; close: () => void }) {
  const [name, setName] = useState(c.name)
  const [description, setDescription] = useState(c.description)
  const [type, setType] = useState<NodeType>(c.type)
  const [kind, setKind] = useState(c.kind ?? '')
  const [area, setArea] = useState<string>(c.life_area)
  const [aliases, setAliases] = useState(c.aliases.join(', '))
  const { error, confirmKeys, save } = useEditor(decide, c.key, close, c.decision?.as_new ? { as_new: true } : {})
  const kinds = NODE_KINDS[type] ?? []

  function changes(): Record<string, unknown> {
    const out: Record<string, unknown> = {}
    if (name !== c.name) out.name = name
    if (description !== c.description) out.description = description
    if (type !== c.type) out.type = type
    if ((kind || null) !== c.kind || type !== c.type) out.kind = kind || null
    if (area !== c.life_area) out.life_area = area
    const list = aliases.split(',').map((a) => a.trim()).filter(Boolean)
    if (list.join(',') !== c.aliases.join(',')) out.aliases = list
    return out
  }

  return (
    <form
      className="review-editor stack"
      onSubmit={(event) => {
        event.preventDefault()
        void save(changes())
      }}
    >
      <label>
        Name
        <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} />
      </label>
      <label>
        Description
        <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={2} />
      </label>
      <div className="row">
        <label>
          Type
          <select value={type} onChange={(e) => setType(e.target.value as NodeType)}>
            {[...CORE_NODE_TYPES, 'unsorted' as const].map((t) => (
              <option key={t} value={t}>
                {TYPE_LABELS[t]}
              </option>
            ))}
          </select>
        </label>
        {kinds.length > 0 && (
          <label>
            Kind
            <select value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">None</option>
              {kinds.map((k) => (
                <option key={k} value={k}>
                  {k.replace('_', ' ')}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          Home
          <select value={area} onChange={(e) => setArea(e.target.value)}>
            {LIFE_AREAS.map((a) => (
              <option key={a} value={a}>
                {LIFE_AREA_LABELS[a]}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label>
        Other names, separated by commas
        <input value={aliases} onChange={(e) => setAliases(e.target.value)} />
      </label>
      <EditorFooter error={error} confirmKeys={confirmKeys} onConfirm={() => save(changes(), true)} close={close} />
    </form>
  )
}

function EditorFooter(props: { error: string | null; confirmKeys: string[]; onConfirm: () => void; close: () => void }) {
  return (
    <>
      {props.error && (
        <p role="alert" className="error">
          {props.error}
        </p>
      )}
      <div className="row">
        {props.confirmKeys.length > 0 ? (
          <button type="button" className="danger small" onClick={props.onConfirm}>
            Remove {props.confirmKeys.length} connection{props.confirmKeys.length === 1 ? '' : 's'} and save
          </button>
        ) : (
          <button type="submit" className="small">
            Save edit
          </button>
        )}
        <button type="button" className="quiet small" onClick={props.close}>
          Cancel
        </button>
      </div>
    </>
  )
}

function RelationshipCard({ relationship: r, decide }: { relationship: ReviewRelationship; decide: Decide }) {
  const [editing, setEditing] = useState(false)
  const label = relationshipLabel(r)
  return (
    <article className={`review-item${r.decision ? ` decided-${r.decision.verdict}` : ''}`} aria-label={label}>
      <div className="review-item-head">
        <span className="kind">Connection</span>
        <DecisionBadge decision={r.decision} />
      </div>
      <h4>{label}</h4>
      {r.context && <p className="muted">During {r.context.name}</p>}
      {(r.valid_from || r.valid_to) && (
        <p className="muted">
          {r.valid_from ?? '…'} to {r.valid_to ?? 'now'}
        </p>
      )}
      <StatusLine status={r.status} line={r.status_line} hypothesis={r.is_hypothesis} />
      <Quotes quotes={r.quotes} />
      <Actions
        itemKey={r.key}
        label={label}
        decide={decide}
        note={r.note}
        does="Approve: a line joins the two runes, and these words are what it rests on."
        onEdit={() => setEditing(!editing)}
      />
      {editing && <RelationshipEditor relationship={r} decide={decide} close={() => setEditing(false)} />}
    </article>
  )
}

function RelationshipEditor({ relationship: r, decide, close }: { relationship: ReviewRelationship; decide: Decide; close: () => void }) {
  const [type, setType] = useState<string>(r.type)
  const [from, setFrom] = useState(r.valid_from ?? '')
  const [to, setTo] = useState(r.valid_to ?? '')
  const { error, confirmKeys, save } = useEditor(decide, r.key, close)
  function changes(): Record<string, unknown> {
    const out: Record<string, unknown> = {}
    if (type !== r.type) out.type = type
    if ((from || null) !== r.valid_from) out.valid_from = from || null
    if ((to || null) !== r.valid_to) out.valid_to = to || null
    return out
  }
  return (
    <form
      className="review-editor stack"
      onSubmit={(event) => {
        event.preventDefault()
        void save(changes())
      }}
    >
      <div className="row">
        <label>
          Type
          <select value={type} onChange={(e) => setType(e.target.value)}>
            {RELATIONSHIP_TYPES.map((t) => (
              <option key={t} value={t}>
                {t.replace(/_/g, ' ').toLowerCase()}
              </option>
            ))}
          </select>
        </label>
        <label>
          From
          <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        </label>
        <label>
          To
          <input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </label>
      </div>
      <EditorFooter error={error} confirmKeys={confirmKeys} onConfirm={() => save(changes(), true)} close={close} />
    </form>
  )
}

function StatementCard({ statement: s, decide, names }: { statement: ReviewStatement; decide: Decide; names: Map<string, string> }) {
  const [editing, setEditing] = useState(false)
  const used = s.evidence_for.length
  return (
    <article className={`review-item${s.decision ? ` decided-${s.decision.verdict}` : ''}`} aria-label={`Said: ${s.text}`}>
      <div className="review-item-head">
        <span className={`speaker speaker-${s.speaker_role}`}>{SPEAKERS[s.speaker_role]}</span>
        <span className="tag">{s.kind}</span>
        <DecisionBadge decision={s.decision} />
      </div>
      <blockquote className="review-statement-quote">{s.quote}</blockquote>
      <p className="description">{s.text}</p>
      {(s.about_time_text || s.about_from) && (
        <p className="muted">About {s.about_time_text ?? `${s.about_from ?? ''} to ${s.about_to ?? ''}`}</p>
      )}
      <Actions
        itemKey={s.key}
        label={`statement “${s.text}”`}
        decide={decide}
        note={s.note}
        does="Approve: these words are kept, as what runes and connections rest on. Reject: they are taken out of all of them."
        onEdit={() => setEditing(!editing)}
        rejectWarning={
          used
            ? `This removes it as evidence for ${s.evidence_for.map((k) => names.get(k) ?? 'an item').join('; ')}. A new rune left with no words behind it is rejected with it.`
            : undefined
        }
      />
      {editing && <StatementEditor statement={s} decide={decide} close={() => setEditing(false)} />}
    </article>
  )
}

function StatementEditor({ statement: s, decide, close }: { statement: ReviewStatement; decide: Decide; close: () => void }) {
  const [text, setText] = useState(s.text)
  const [kind, setKind] = useState<string>(s.kind)
  const [about, setAbout] = useState(s.about_time_text ?? '')
  const { error, confirmKeys, save } = useEditor(decide, s.key, close)
  function changes(): Record<string, unknown> {
    const out: Record<string, unknown> = {}
    if (text !== s.text) out.text = text
    if (kind !== s.kind) out.kind = kind
    if ((about || null) !== s.about_time_text) out.about_time_text = about || null
    return out
  }
  return (
    <form
      className="review-editor stack"
      onSubmit={(event) => {
        event.preventDefault()
        void save(changes())
      }}
    >
      <p className="muted">The quote is verbatim and cannot be edited.</p>
      <label>
        Restated
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} required />
      </label>
      <div className="row">
        <label>
          Kind
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            {STATEMENT_KINDS.map((k) => (
              <option key={k} value={k}>
                {k}
              </option>
            ))}
          </select>
        </label>
        <label>
          About when
          <input value={about} onChange={(e) => setAbout(e.target.value)} />
        </label>
      </div>
      <EditorFooter error={error} confirmKeys={confirmKeys} onConfirm={() => save(changes(), true)} close={close} />
    </form>
  )
}
