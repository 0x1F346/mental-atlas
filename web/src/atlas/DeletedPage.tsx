import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type DeletedItem } from '../api/client'
import { TYPE_LABELS } from '../map/appearance'
import { useItemChange } from '../map/useItemChange'
import { REASON_LABELS } from '../review/labels'
import { formatDate } from '../sources/labels'
import type { NodeType } from '../api/generated/vocabulary'

const KIND_LABELS: Record<DeletedItem['kind'], string> = {
  nodes: 'Concept',
  edges: 'Relationship',
  statements: 'Statement',
  evidence: 'Quote',
}

function kindLine(item: DeletedItem): string {
  if (item.kind === 'nodes' && item.type) return TYPE_LABELS[item.type as NodeType] ?? KIND_LABELS.nodes
  return KIND_LABELS[item.kind]
}

/** Everything the owner deleted, newest first, each with a way back. */
export default function DeletedPage() {
  const [items, setItems] = useState<DeletedItem[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [version, setVersion] = useState(0)
  const [restoring, setRestoring] = useState<string | null>(null)
  const change = useItemChange()

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/deleted')
      .then((result) => !cancelled && setItems(unwrap(result)))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [version])

  async function restore(item: DeletedItem) {
    setRestoring(item.id)
    const applied = await change.run(() =>
      api
        .POST('/api/v1/{kind}/{item_id}/restore', { params: { path: { kind: item.kind, item_id: item.id } } })
        .then(unwrap),
    )
    setRestoring(null)
    if (applied) setVersion((v) => v + 1)
  }

  return (
    <main className="page deleted-page">
      <h1>Deleted</h1>
      <p className="lede">
        Deleted items are out of your atlas and of everything that reads it. They stay here until you restore them or
        purge them in <Link to="/settings">Settings</Link>.
      </p>
      {failed && (
        <p role="alert" className="error">
          Could not load what you deleted.
        </p>
      )}
      {change.error && (
        <p role="alert" className="error">
          {change.error.message}
        </p>
      )}
      {items?.length === 0 && <p className="muted">Nothing is deleted.</p>}
      <ul className="deleted-list">
        {items?.map((item) => (
          <li key={`${item.kind}:${item.id}`} className="deleted-item">
            <div>
              <p className="kind">{kindLine(item)}</p>
              <p className="deleted-title">{item.title}</p>
              <p className="muted">
                Deleted on {formatDate(item.deleted_at)}
                {item.reason ? ` · ${REASON_LABELS[item.reason]}` : ''}
                {item.also_deleted > 0 ? ` · ${item.also_deleted} more went with it` : ''}
                {item.source_title ? ` · ${item.source_title}` : ''}
              </p>
            </div>
            <button
              type="button"
              onClick={() => restore(item)}
              disabled={restoring !== null}
              aria-label={`Restore ${item.title}`}
            >
              {restoring === item.id ? 'Restoring…' : 'Restore'}
            </button>
          </li>
        ))}
      </ul>
    </main>
  )
}
