import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import {
  api,
  ApiFailure,
  unwrap,
  type DecisionIn,
  type ReviewConcept,
  type ReviewDecision,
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
import { REASON_LABELS, VERDICT_LABELS, relationshipLabel } from './labels'

type Reason = keyof typeof REASON_LABELS
type DecisionBody = Partial<DecisionIn> & Pick<DecisionIn, 'verdict'>
type Decide = (key: string, body: DecisionBody) => Promise<void>

const SPEAKERS = { self: 'Me', therapist: 'My therapist', other: 'Someone else' } as const

/** The review window: every item a source proposes, decided one by one, then committed. */
export default function ReviewPage() {
  const { sourceId = '' } = useParams()
  const navigate = useNavigate()
  const then = useSearchParams()[0].get('then')
  const [doc, setDoc] = useState<ReviewWindow | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const path = { source_id: sourceId }

  useEffect(() => {
    api
      .GET('/api/v1/sources/{source_id}/review', { params: { path: { source_id: sourceId } } })
      .then((result) => setDoc(unwrap(result)))
      .catch((failure: unknown) =>
        setError(failure instanceof ApiFailure ? failure.message : 'Could not load the review.'),
      )
  }, [sourceId])

  // One decision at a time, in the order they were made. Each answer is the whole
  // window: with two on their way, the older answer could land last and be the one shown.
  const sending = useRef<Promise<unknown>>(Promise.resolve())
  const decide: Decide = useCallback(
    (key, body) => {
      const sent = sending.current.then(async () => {
        const result = await api.PUT('/api/v1/sources/{source_id}/review/items/{item_key}', {
          params: { path: { source_id: sourceId, item_key: key } },
          body: { as_new: false, confirm: false, ...body },
        })
        setDoc(unwrap(result))
      })
      // A decision that failed is reported where it was made; the next one still goes.
      sending.current = sent.catch(() => undefined)
      return sent
    },
    [sourceId],
  )

  async function bulk(group: 'all' | 'concepts' | 'unsorted' | 'relationships' | 'statements', nodeType?: NodeType) {
    setBusy(true)
    try {
      const result = await api.POST('/api/v1/sources/{source_id}/review/bulk', {
        params: { path },
        body: { group, node_type: nodeType ?? null },
      })
      setDoc(unwrap(result))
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
      navigate(then === 'atlas' ? `/atlas?arriving=${sourceId}` : `/sources/${sourceId}`)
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

  const byType = new Map<string, ReviewConcept[]>()
  for (const concept of doc.concepts) byType.set(concept.type, [...(byType.get(concept.type) ?? []), concept])
  const names = new Map<string, string>()
  for (const c of [...doc.concepts, ...doc.unsorted]) names.set(c.key, c.name)
  for (const r of doc.relationships) names.set(r.key, relationshipLabel(r))

  return (
    <main className="page review-page">
      <header className="review-head">
        <p className="eyebrow">
          Review · {KIND_LABELS[doc.source.kind]} · {formatDate(doc.source.occurred_at)}
        </p>
        <h1>{doc.source.title}</h1>
        {doc.total === 0 ? (
          <>
            {/* Nothing to decide: one press puts it away (D-141). */}
            <p className="lede">Nothing was found in this for your atlas. There is nothing to decide.</p>
            <div className="review-bar" role="status">
              <button type="button" disabled={busy} onClick={commit}>
                Put it away
              </button>
            </div>
          </>
        ) : (
          <>
            <p className="lede">
              Nothing from this source is in your atlas yet. Approve, edit or reject each item, then commit.
              Leaving keeps your decisions.
            </p>
            <div className="review-bar" role="status">
              <span>
                {doc.decided} of {doc.total} decided
              </span>
              <button type="button" className="quiet small" disabled={busy || doc.can_commit} onClick={() => bulk('all')}>
                Approve all remaining
              </button>
              <button type="button" disabled={busy || !doc.can_commit} onClick={commit}>
                Commit to the atlas
              </button>
            </div>
          </>
        )}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </header>

      {doc.unmatched.length > 0 && (
        <section className="card review-unmatched" aria-label="Earlier decisions that no longer match">
          <h2>Earlier decisions that match nothing now</h2>
          <p className="muted">This source was extracted again. These decisions found no item to apply to.</p>
          <ul>
            {doc.unmatched.map((u, index) => (
              <li key={index}>
                {VERDICT_LABELS[u.verdict]}: {u.label}
                {u.reason ? ` (${REASON_LABELS[u.reason]})` : ''} · {formatDate(u.decided_at)}
              </li>
            ))}
          </ul>
        </section>
      )}

      <Group
        title="Concepts"
        count={doc.concepts.length}
        onApprove={() => bulk('concepts')}
        busy={busy}
        undecided={doc.concepts.some((c) => !c.decision)}
      >
        {[...byType.entries()].map(([type, concepts]) => (
          <Group
            key={type}
            sub
            title={TYPE_LABELS[type as NodeType]}
            count={concepts.length}
            onApprove={() => bulk('concepts', type as NodeType)}
            busy={busy}
            undecided={concepts.some((c) => !c.decision)}
          >
            {concepts.map((c) => (
              <ConceptCard key={c.key} concept={c} decide={decide} names={names} />
            ))}
          </Group>
        ))}
      </Group>

      <Group
        title="Relationships"
        count={doc.relationships.length}
        onApprove={() => bulk('relationships')}
        busy={busy}
        undecided={doc.relationships.some((r) => !r.decision)}
      >
        {doc.relationships.map((r) => (
          <RelationshipCard key={r.key} relationship={r} decide={decide} />
        ))}
      </Group>

      <Group
        title="Statements"
        count={doc.statements.length}
        onApprove={() => bulk('statements')}
        busy={busy}
        undecided={doc.statements.some((s) => !s.decision)}
      >
        {doc.statements.map((s) => (
          <StatementCard key={s.key} statement={s} decide={decide} names={names} />
        ))}
      </Group>

      {doc.unsorted.length > 0 && (
        <Group
          title="Unsorted"
          count={doc.unsorted.length}
          onApprove={() => bulk('unsorted')}
          busy={busy}
          undecided={doc.unsorted.some((c) => !c.decision)}
        >
          {doc.unsorted.map((c) => (
            <ConceptCard key={c.key} concept={c} decide={decide} names={names} />
          ))}
        </Group>
      )}
    </main>
  )
}

function Group(props: {
  title: string
  count: number
  sub?: boolean
  busy: boolean
  undecided: boolean
  onApprove: () => void
  children: ReactNode
}) {
  const Heading = props.sub ? 'h3' : 'h2'
  return (
    <section className={props.sub ? 'review-subgroup' : 'review-group'} aria-label={props.title}>
      <div className="section-head">
        <Heading>
          {props.title} <span className="muted">({props.count})</span>
        </Heading>
        {props.undecided && (
          <button type="button" className="quiet small" disabled={props.busy} onClick={props.onApprove}>
            Approve all {props.sub ? props.title : props.title.toLowerCase()}
          </button>
        )}
      </div>
      <div className="review-items">{props.children}</div>
    </section>
  )
}

function DecisionBadge({ decision }: { decision: ReviewDecision | null }) {
  if (!decision) return <span className="tag">Not decided</span>
  return (
    <span className={`tag verdict-${decision.verdict}`} data-testid="verdict">
      {VERDICT_LABELS[decision.verdict]}
      {decision.as_new ? ' as new' : ''}
      {decision.reason ? ` · ${REASON_LABELS[decision.reason]}` : ''}
      {decision.carried ? ' · from before' : ''}
    </span>
  )
}

function Quotes({ quotes }: { quotes: ReviewQuote[] }) {
  return (
    <ul className="quotes review-quotes">
      {quotes.map((q, index) => (
        <li key={`${q.statement_key}-${index}`} className="review-quote">
          <span className={`speaker speaker-${q.speaker_role}`}>{SPEAKERS[q.speaker_role]}</span>
          {q.stance === 'contradicts' && <span className="tag">Contradicts</span>}
          {q.basis === 'implied' && <span className="tag basis-implied">Implied</span>}
          <blockquote>{q.quote}</blockquote>
        </li>
      ))}
    </ul>
  )
}

/** Approve, edit and reject, shared by every kind of item. */
function Actions(props: {
  itemKey: string
  decision: ReviewDecision | null
  decide: Decide
  label: string
  canEdit: boolean
  editing: boolean
  setEditing: (value: boolean) => void
  rejectWarning?: string
  extra?: ReactNode
}) {
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState<Reason | ''>('')
  const [error, setError] = useState<string | null>(null)

  async function run(body: DecisionBody) {
    setError(null)
    try {
      await props.decide(props.itemKey, body)
      setRejecting(false)
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : 'Could not save the decision.')
    }
  }

  return (
    <div className="review-actions">
      <div className="row">
        <button
          type="button"
          className="quiet small"
          aria-label={`Approve ${props.label}`}
          onClick={() => run({ verdict: 'approved' })}
        >
          Approve
        </button>
        {props.canEdit && (
          <button
            type="button"
            className="quiet small"
            aria-label={`Edit ${props.label}`}
            onClick={() => props.setEditing(!props.editing)}
          >
            Edit
          </button>
        )}
        <button
          type="button"
          className="quiet small danger"
          aria-label={`Reject ${props.label}`}
          onClick={() => setRejecting(!rejecting)}
        >
          Reject
        </button>
        {props.extra}
      </div>
      {rejecting && (
        <div className="row review-reject">
          <label className="inline">
            Why
            <select value={reason} onChange={(e) => setReason(e.target.value as Reason | '')}>
              <option value="">No reason given</option>
              {Object.entries(REASON_LABELS).map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
          </label>
          {props.rejectWarning && <p className="muted">{props.rejectWarning}</p>}
          <button
            type="button"
            className="small danger"
            aria-label={`Confirm rejecting ${props.label}`}
            onClick={() => run({ verdict: 'rejected', reason: reason || null })}
          >
            Reject
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </div>
  )
}

function ConceptCard({ concept: c, decide, names }: { concept: ReviewConcept; decide: Decide; names: Map<string, string> }) {
  const [editing, setEditing] = useState(false)
  const editable = c.is_new || c.decision?.as_new === true
  const needed = c.needed_by.length
  const relationship = relationshipOf(c.attributes)
  const otherNames = namesToShow(c.aliases, relationship)
  return (
    <article className={`review-item${c.decision ? ` decided-${c.decision.verdict}` : ''}`} aria-label={c.name}>
      <div className="review-item-head">
        <span className="kind">
          <Icon name={typeIcon(c.type)} size={15} /> {TYPE_LABELS[c.type]}
          {c.kind ? ` · ${c.kind.replace('_', ' ')}` : ''}
          {relationship ? ` · ${relationship}` : ''} · {LIFE_AREA_LABELS[c.life_area]}
        </span>
        <DecisionBadge decision={c.decision} />
      </div>
      <h4>{c.name}</h4>
      {otherNames.length > 0 && <p className="muted">Also called {otherNames.join(', ')}</p>}
      {c.description && <p className="description">{c.description}</p>}
      <p className="row review-match">
        {c.is_new ? (
          <span className="tag">New</span>
        ) : (
          <span className="tag">Joins “{c.joins?.name}” already in your atlas</span>
        )}
        {c.removed_on && (
          <span className="tag hypothesis" role="note">
            You removed this on {formatDate(c.removed_on)}
          </span>
        )}
      </p>
      <StatusLine status={c.status} line={c.status_line} hypothesis={c.is_hypothesis} />
      <Quotes quotes={c.quotes} />
      {c.type === 'person' && c.is_new && !c.decision && <WhoIsThis concept={c} decide={decide} />}
      <Actions
        itemKey={c.key}
        label={c.name}
        decision={c.decision}
        decide={decide}
        canEdit={editable}
        editing={editing}
        setEditing={setEditing}
        rejectWarning={
          needed ? `This also rejects ${needed} relationship${needed === 1 ? '' : 's'}: ${c.needed_by.map((k) => names.get(k)).join('; ')}.` : undefined
        }
        extra={
          !c.is_new && (
            <button
              type="button"
              className="quiet small"
              aria-label={`Make a new rune of ${c.name}`}
              onClick={() => decide(c.key, { verdict: 'approved', as_new: true })}
            >
              Make new rune
            </button>
          )
        }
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
            Remove {props.confirmKeys.length} relationship{props.confirmKeys.length === 1 ? '' : 's'} and save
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
        <span className="kind">Relationship</span>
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
        decision={r.decision}
        decide={decide}
        canEdit
        editing={editing}
        setEditing={setEditing}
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
    <article className={`review-item${s.decision ? ` decided-${s.decision.verdict}` : ''}`} aria-label={`Statement: ${s.text}`}>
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
        decision={s.decision}
        decide={decide}
        canEdit
        editing={editing}
        setEditing={setEditing}
        rejectWarning={
          used
            ? `This removes it as evidence for ${s.evidence_for.map((k) => names.get(k) ?? 'an item').join('; ')}. A new concept left with no evidence is rejected with it.`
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
