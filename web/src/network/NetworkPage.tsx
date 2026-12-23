import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap } from '../api/client'
import { LIFE_AREA_LABELS } from '../api/generated/vocabulary'
import { TYPE_LABELS } from '../map/appearance'
import SvgNetworkRenderer from './SvgNetworkRenderer'
import type { Network, NetworkRenderer } from './types'

const Renderer: NetworkRenderer = SvgNetworkRenderer
const RELATION_WORDS: Record<string, string> = {
  LED_TO: 'led to',
  OCCURRED_IN: 'occurred in',
  ABOUT: 'is about',
  CAME_FROM: 'came from',
  HOLDS: 'holds',
  HAS: 'has',
  BELONGS_TO: 'belongs to',
  INVOLVES: 'involves',
  PART_OF: 'is part of',
  SERVES: 'serves',
}

/**
 * The network view (M29-T3): the same concepts and relationships as the map, drawn by
 * what relates them and not by where they sit in a life. Read-only.
 */
export default function NetworkPage() {
  const [network, setNetwork] = useState<Network | null>(null)
  const [failed, setFailed] = useState(false)
  const [selectedId, setSelectedId] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/network')
      .then((result) => !cancelled && setNetwork(unwrap(result)))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [])

  if (failed) {
    return (
      <main className="page">
        <p role="alert" className="error">
          Could not load the network.
        </p>
      </main>
    )
  }
  if (!network) return <main className="page" aria-busy="true" />

  const byId = new Map(network.nodes.map((node) => [node.id, node]))
  const selected = selectedId ? byId.get(selectedId) : undefined
  const related = selected
    ? network.edges
        .filter((edge) => edge.from_id === selected.id || edge.to_id === selected.id)
        .map((edge) => ({ edge, out: edge.from_id === selected.id, other: byId.get(edge.from_id === selected.id ? edge.to_id : edge.from_id) }))
    : []

  return (
    <main className="page network-page">
      <h1>Network</h1>
      <p className="muted">
        The concepts in your atlas, drawn by what relates them. A dashed line or outline is a hypothesis. Choose a
        concept to see what it is related to. Nothing can be changed here.
      </p>
      {network.nodes.length === 0 ? (
        <p>There is nothing to draw yet.</p>
      ) : (
        <>
          <p className="muted" data-testid="network-count">
            {network.total > network.nodes.length
              ? `Showing the ${network.nodes.length} concepts with the most behind them, of ${network.total}.`
              : `${network.nodes.length} ${network.nodes.length === 1 ? 'concept' : 'concepts'}, ${network.edges.length} ${
                  network.edges.length === 1 ? 'relationship' : 'relationships'
                }.`}
          </p>
          <div className="network-area">
            <Renderer network={network} selectedId={selectedId} onSelect={setSelectedId} />
          </div>
        </>
      )}
      {selected && (
        <section className="card stack" aria-label="Chosen concept">
          <h2>{selected.name}</h2>
          <p>
            {TYPE_LABELS[selected.type]} · {LIFE_AREA_LABELS[selected.life_area]} ·{' '}
            {selected.is_hypothesis ? <span className="tag hypothesis">Hypothesis</span> : selected.status_line}
          </p>
          {related.length === 0 ? (
            <p className="muted">Nothing here is related to it.</p>
          ) : (
            <ul className="network-related" aria-label="Related">
              {related.map(({ edge, out, other }) =>
                other ? (
                  <li key={edge.edge_id}>
                    <span className="muted">
                      {out ? `${RELATION_WORDS[edge.type] ?? edge.type} ` : `${other.name} ${RELATION_WORDS[edge.type] ?? edge.type} this`}
                    </span>
                    {out && (
                      <button type="button" className="linklike" onClick={() => setSelectedId(other.id)}>
                        {other.name}
                      </button>
                    )}
                    {!out && (
                      <button type="button" className="linklike" onClick={() => setSelectedId(other.id)}>
                        Go to {other.name}
                      </button>
                    )}
                    {edge.is_hypothesis && <span className="tag hypothesis">Hypothesis</span>}
                  </li>
                ) : null,
              )}
            </ul>
          )}
          <Link to={`/atlas?node=${selected.id}`}>Open in the atlas, with what was said</Link>
        </section>
      )}
    </main>
  )
}
