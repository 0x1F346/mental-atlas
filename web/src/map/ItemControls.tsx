import { useState } from 'react'

import { api, unwrap, type ItemEdit, type ItemReason, type Job } from '../api/client'
import { CORE_NODE_TYPES, LIFE_AREAS, LIFE_AREA_LABELS, type LifeArea, type NodeType } from '../api/generated/vocabulary'
import { REASON_LABELS } from '../review/labels'
import { formatDate } from '../sources/labels'
import { TYPE_LABELS } from './appearance'
import { attributesToSave, LABEL_NAMES, labelValue, ownerFields, parseNames, standingOf } from './labels'
import type { Evidence, Landmark, NodeDetail } from './types'
import { useItemChange } from './useItemChange'

type Mode = 'edit' | 'standing' | 'delete' | 'merge' | 'split' | 'history' | null

const ACTION_LABELS: Record<ItemEdit['action'], string> = {
  edit: 'Edited',
  delete: 'Deleted',
  restore: 'Restored',
  merge: 'Merged',
  split: 'Split',
}

interface Props {
  /** The selected concept; null when a relationship is selected. */
  node: NodeDetail | null
  evidence: Evidence
  landmarks: Landmark[]
  /** Called once the worker has applied a change. `gone` when the item left the map. */
  onApplied: (gone: boolean) => void
}

/** What a logged change did, field by field, for the history list. */
function changedFields(entry: ItemEdit): string[] {
  const before = entry.before ?? {}
  const after = entry.after ?? {}
  return Object.keys(after)
    .filter((key) => key in before && JSON.stringify(before[key]) !== JSON.stringify(after[key]))
    .map((key) => `${key.replace(/_/g, ' ')}: ${String(before[key] ?? '—')} → ${String(after[key] ?? '—')}`)
}

/** The owner's tools for a committed item: edit, delete, merge, split, and its history. */
export default function ItemControls({ node, evidence, landmarks, onApplied }: Props) {
  const kind = node ? 'nodes' : 'edges'
  const id = node ? node.id : evidence.target_id
  const [mode, setMode] = useState<Mode>(null)
  const change = useItemChange()
  const [reason, setReason] = useState<ItemReason | ''>('')
  const [name, setName] = useState(node?.name ?? '')
  const [description, setDescription] = useState(node?.description ?? '')
  const [lifeArea, setLifeArea] = useState<LifeArea>(node?.life_area ?? 'self')
  const [nodeType, setNodeType] = useState<NodeType>(node?.type ?? 'feeling')
  const [labels, setLabels] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      Object.entries(node?.attributes ?? {})
        .filter(([, value]) => typeof value === 'string')
        .map(([field, value]) => [field, String(value)]),
    ),
  )
  const [otherNames, setOtherNames] = useState((node?.aliases ?? []).join(', '))
  const [alsoIn, setAlsoIn] = useState<Set<LifeArea>>(new Set(node?.also_in ?? []))
  const [into, setInto] = useState('')
  const [splitIds, setSplitIds] = useState<Set<string>>(new Set())
  const [splitName, setSplitName] = useState('')
  const [history, setHistory] = useState<ItemEdit[] | null>(null)
  const isSelf = node?.is_self ?? false
  const standing = node && !isSelf ? standingOf(node.type) : null
  const stands = standing ? String(node?.attributes[standing.field] ?? '') : ''

  function open(next: Mode) {
    change.clear()
    setMode(mode === next ? null : next)
    if (next === 'history' && mode !== 'history') {
      api
        .GET('/api/v1/{kind}/{item_id}/history', { params: { path: { kind, item_id: id } } })
        .then((result) => setHistory(unwrap(result)))
        .catch(() => setHistory([]))
    }
  }

  async function apply(send: () => Promise<Job>, leaves: boolean) {
    if (await change.run(send)) {
      setMode(null)
      onApplied(leaves)
    }
  }

  function saveEdit(confirm: boolean) {
    if (!node) return
    const changes: Record<string, unknown> = {}
    if (name.trim() !== node.name) changes.name = name.trim()
    if (description.trim() !== (node.description ?? '')) changes.description = description.trim()
    if (lifeArea !== node.life_area) changes.life_area = lifeArea
    if (nodeType !== node.type) changes.type = nodeType
    if (!isSelf) {
      const attributes = attributesToSave(node.attributes, labels, nodeType, nodeType !== node.type)
      if (attributes) changes.attributes = attributes
    }
    if (!isSelf) {
      const areas = LIFE_AREAS.filter((area) => alsoIn.has(area) && area !== lifeArea)
      if ([...areas].sort().join() !== [...node.also_in].sort().join()) changes.also_in = areas
    }
    const names = parseNames(otherNames)
    if (names.join('\n') !== node.aliases.join('\n')) changes.aliases = names
    if (Object.keys(changes).length === 0) return setMode(null)
    void apply(
      () =>
        api
          .PATCH('/api/v1/{kind}/{item_id}', {
            params: { path: { kind, item_id: id } },
            body: { changes, confirm, reason: reason || null },
          })
          .then(unwrap),
      false,
    )
  }

  function mark(field: string, value: string) {
    if (!node) return
    const kept = Object.entries(node.attributes).filter(([key]) => key !== 'is_self')
    void apply(
      () =>
        api
          .PATCH('/api/v1/{kind}/{item_id}', {
            params: { path: { kind, item_id: id } },
            body: { changes: { attributes: { ...Object.fromEntries(kept), [field]: value } }, confirm: false, reason: null },
          })
          .then(unwrap),
      false,
    )
  }

  function remove() {
    void apply(
      () =>
        api
          .DELETE('/api/v1/{kind}/{item_id}', {
            params: { path: { kind, item_id: id }, query: { reason: reason || null } },
          })
          .then(unwrap),
      true,
    )
  }

  function merge() {
    if (!into) return
    void apply(
      () =>
        api
          .POST('/api/v1/nodes/{node_id}/merge', {
            params: { path: { node_id: id } },
            body: { into, reason: reason || null },
          })
          .then(unwrap),
      true,
    )
  }

  function split() {
    if (splitIds.size === 0 || !splitName.trim()) return
    void apply(
      () =>
        api
          .POST('/api/v1/nodes/{node_id}/split', {
            params: { path: { node_id: id } },
            body: { statement_ids: [...splitIds], changes: { name: splitName.trim() }, reason: reason || null },
          })
          .then(unwrap),
      false,
    )
  }

  const mergeTargets = node
    ? landmarks.filter((mark) => mark.type === node.type && mark.id !== node.id && !mark.is_self)
    : []
  const statementIds = [...new Set(evidence.items.map((item) => item.statement_id))]
  const reasonPicker = (
    <label className="field">
      Why (optional)
      <select value={reason} onChange={(event) => setReason(event.target.value as ItemReason | '')}>
        <option value="">No reason given</option>
        {Object.entries(REASON_LABELS).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
    </label>
  )

  return (
    <section aria-label="Change this" className="panel-section item-controls">
      <div className="item-actions" role="group" aria-label="Actions">
        {node && (
          <button type="button" className="linklike" aria-pressed={mode === 'edit'} onClick={() => open('edit')}>
            Edit
          </button>
        )}
        {standing && (
          <button type="button" className="linklike" aria-pressed={mode === 'standing'} onClick={() => open('standing')}>
            Where it stands
          </button>
        )}
        {node && !isSelf && mergeTargets.length > 0 && (
          <button type="button" className="linklike" aria-pressed={mode === 'merge'} onClick={() => open('merge')}>
            Merge
          </button>
        )}
        {node && !isSelf && statementIds.length > 1 && (
          <button type="button" className="linklike" aria-pressed={mode === 'split'} onClick={() => open('split')}>
            Split
          </button>
        )}
        {!isSelf && (
          <button type="button" className="linklike" aria-pressed={mode === 'delete'} onClick={() => open('delete')}>
            Delete
          </button>
        )}
        <button type="button" className="linklike" aria-pressed={mode === 'history'} onClick={() => open('history')}>
          History
        </button>
      </div>

      {mode === 'edit' && node && (
        <form
          className="item-form"
          aria-label="Edit this concept"
          onSubmit={(event) => {
            event.preventDefault()
            saveEdit(false)
          }}
        >
          <label className="field">
            Name
            <input value={name} onChange={(event) => setName(event.target.value)} required />
          </label>
          <label className="field">
            Description
            <textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={2} />
          </label>
          {!isSelf && (
            <>
              <label className="field">
                Type
                <select value={nodeType} onChange={(event) => setNodeType(event.target.value as NodeType)}>
                  {CORE_NODE_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {TYPE_LABELS[type]}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Life area
                <select value={lifeArea} onChange={(event) => setLifeArea(event.target.value as LifeArea)}>
                  {LIFE_AREAS.map((area) => (
                    <option key={area} value={area}>
                      {LIFE_AREA_LABELS[area]}
                    </option>
                  ))}
                </select>
              </label>
              <fieldset className="field also-in">
                <legend>Also appears in</legend>
                {LIFE_AREAS.filter((area) => area !== lifeArea).map((area) => (
                  <label key={area} className="check">
                    <input
                      type="checkbox"
                      checked={alsoIn.has(area)}
                      onChange={() => {
                        const next = new Set(alsoIn)
                        if (next.has(area)) next.delete(area)
                        else next.add(area)
                        setAlsoIn(next)
                      }}
                    />
                    {LIFE_AREA_LABELS[area]}
                  </label>
                ))}
              </fieldset>
              {Object.entries(ownerFields(nodeType)).map(([field, values]) => (
                <label className="field" key={field}>
                  {LABEL_NAMES[field] ?? field}
                  <select
                    value={labels[field] ?? ''}
                    onChange={(event) => setLabels({ ...labels, [field]: event.target.value })}
                  >
                    <option value="">Not set</option>
                    {values.map((value) => (
                      <option key={value} value={value}>
                        {labelValue(value)}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </>
          )}
          <label className="field">
            Other names
            <input
              value={otherNames}
              onChange={(event) => setOtherNames(event.target.value)}
              placeholder="Separate names with commas"
            />
          </label>
          <p className="muted">The old name is kept as another name for it.</p>
          {change.error?.code === 'relationships_would_go' ? (
            <p role="alert" className="warning">
              {change.error.message}{' '}
              <button type="button" onClick={() => saveEdit(true)} disabled={change.pending}>
                Change it anyway
              </button>
            </p>
          ) : null}
          <button type="submit" disabled={change.pending}>
            {change.pending ? 'Saving…' : 'Save'}
          </button>
        </form>
      )}

      {mode === 'standing' && standing && (
        <div className="item-form" role="group" aria-label="Where it stands">
          <p className="muted">What is over stays in your atlas, drawn faintly, as what was true then.</p>
          <div className="standing-choices">
            {standing.values.map((value) => (
              <button
                key={value}
                type="button"
                className="chip"
                aria-pressed={stands === value}
                disabled={change.pending || stands === value}
                onClick={() => mark(standing.field, value)}
              >
                {labelValue(value)}
              </button>
            ))}
          </div>
        </div>
      )}

      {mode === 'delete' && (
        <div className="item-form" role="group" aria-label="Delete">
          <p>
            {node
              ? `This removes it from your map${node.relationships.length > 0 ? `, with its ${node.relationships.length} relationship${node.relationships.length === 1 ? '' : 's'}` : ''}. You can restore it from Deleted.`
              : 'This removes the relationship from your map. You can restore it from Deleted.'}
          </p>
          {reasonPicker}
          <button type="button" className="danger" onClick={remove} disabled={change.pending}>
            {change.pending ? 'Deleting…' : 'Delete'}
          </button>
        </div>
      )}

      {mode === 'merge' && node && (
        <div className="item-form" role="group" aria-label="Merge">
          <label className="field">
            Merge “{node.name}” into
            <select value={into} onChange={(event) => setInto(event.target.value)}>
              <option value="">Choose a concept</option>
              {mergeTargets.map((mark) => (
                <option key={mark.id} value={mark.id}>
                  {mark.name}
                </option>
              ))}
            </select>
          </label>
          <p className="muted">Its quotes, relationships and names move over. This cannot be undone; split instead.</p>
          {reasonPicker}
          <button type="button" onClick={merge} disabled={!into || change.pending}>
            {change.pending ? 'Merging…' : 'Merge'}
          </button>
        </div>
      )}

      {mode === 'split' && node && (
        <div className="item-form" role="group" aria-label="Split">
          <p>Choose the quotes that belong to a different concept.</p>
          <ul className="split-quotes">
            {evidence.items.map((item) => (
              <li key={item.id}>
                <label>
                  <input
                    type="checkbox"
                    checked={splitIds.has(item.statement_id)}
                    onChange={() => {
                      const next = new Set(splitIds)
                      if (next.has(item.statement_id)) next.delete(item.statement_id)
                      else next.add(item.statement_id)
                      setSplitIds(next)
                    }}
                  />
                  “{item.quote}”
                </label>
              </li>
            ))}
          </ul>
          <label className="field">
            Name of the new concept
            <input value={splitName} onChange={(event) => setSplitName(event.target.value)} />
          </label>
          <button
            type="button"
            onClick={split}
            disabled={splitIds.size === 0 || splitIds.size === statementIds.length || !splitName.trim() || change.pending}
          >
            {change.pending ? 'Splitting…' : 'Split off'}
          </button>
        </div>
      )}

      {mode === 'history' && (
        <div className="item-history">
          {history === null && <p className="muted">Loading…</p>}
          {history?.length === 0 && <p className="muted">You have not changed this.</p>}
          <ol>
            {history?.map((entry) => (
              <li key={entry.id}>
                <span>
                  {ACTION_LABELS[entry.action]} on {formatDate(entry.edited_at)}
                  {entry.reason ? ` · ${REASON_LABELS[entry.reason]}` : ''}
                  {entry.proposed ? ' · suggested in a review, and approved by you' : ''}
                  {entry.reapplied ? ' · applied again after a reprocess' : ''}
                </span>
                {changedFields(entry).map((line) => (
                  <span key={line} className="sub">
                    {line}
                  </span>
                ))}
              </li>
            ))}
          </ol>
        </div>
      )}

      {change.error && change.error.code !== 'relationships_would_go' && (
        <p role="alert" className="error">
          {change.error.message}
        </p>
      )}
    </section>
  )
}
