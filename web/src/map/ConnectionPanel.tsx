import { Icon, typeIcon } from '../icons'
import { TYPE_LABELS } from './appearance'
import { phrasesOf } from './relationships'
import type { Connections } from './types'

interface Props {
  connections: Connections
  /** Relationship types switched off on the map. */
  hiddenTypes: ReadonlySet<string>
  onSelectNode: (id: string) => void
  /** Open one relationship's quotes: the concept it starts from, and the relationship. */
  onOpenEdge: (fromId: string, edgeId: string) => void
  onClose: () => void
  /** The colour of the part of life a concept belongs to. */
  colourOf?: (id: string) => string | undefined
}

type Summary = Connections['first']
type Edge = Connections['edges'][number]

/** The concepts in between, under their type, in the order the API gave them (nearest first). */
export function byType(nodes: Summary[]): [Summary['type'], Summary[]][] {
  const groups = new Map<Summary['type'], Summary[]>()
  for (const node of nodes) groups.set(node.type, [...(groups.get(node.type) ?? []), node])
  return [...groups.entries()]
}

const SHOWN_FIRST = 5

/** The concepts in between with most behind them first: how often the relationships that
 * run through each were said. Equal ones keep the order the API gave them. */
export function byWeight({ between, edges }: Connections): Summary[] {
  const said = new Map<string, number>()
  for (const edge of edges) {
    for (const id of [edge.from_id, edge.to_id]) said.set(id, (said.get(id) ?? 0) + edge.evidence_count)
  }
  return [...between].sort((a, b) => (said.get(b.id) ?? 0) - (said.get(a.id) ?? 0))
}

/** What lies between two concepts: the concepts on the way and the relationships used. */
export default function ConnectionPanel({ connections, hiddenTypes, onSelectNode, onOpenEdge, onClose, colourOf }: Props) {
  const { first, second, between } = connections
  const names = new Map([first, second, ...between].map((node) => [node.id, node.name]))
  const edges = connections.edges.filter((edge) => !hiddenTypes.has(edge.type))
  const unseen = connections.edges.length - edges.length
  // Two concepts can have a great deal between them: what matters most is shown, and the
  // rest is one press away (D-150).
  const ordered = byWeight(connections)
  const main = ordered.slice(0, SHOWN_FIRST)
  const rest = ordered.slice(SHOWN_FIRST)
  const inRest = new Set(rest.map((node) => node.id))
  const throughRest = (edge: Edge) => inRest.has(edge.from_id) || inRest.has(edge.to_id)
  const steps = edges.filter((edge) => !throughRest(edge))
  const moreSteps = edges.filter(throughRest)
  const chip = (node: Summary) => (
    <button
      type="button"
      className={`chip${node.is_hypothesis ? ' hypothesis' : ''}`}
      onClick={() => onSelectNode(node.id)}
    >
      <span style={{ color: colourOf?.(node.id) }}>
        <Icon name={typeIcon(node.type)} size={14} />
      </span>
      {node.name}
      {node.is_hypothesis && <span className="cited-guess"> (a guess)</span>}
    </button>
  )
  const grouped = (nodes: Summary[]) =>
    byType(nodes).map(([type, ofType]) => (
      <div key={type} className="related-group">
        <h4>{TYPE_LABELS[type]}</h4>
        <ul>
          {ofType.map((node) => (
            <li key={node.id}>{chip(node)}</li>
          ))}
        </ul>
      </div>
    ))
  const listed = (some: Edge[]) => (
    <ul className="connection-steps">
      {some.map((edge) => (
        <li key={edge.edge_id}>
          <button type="button" className="linklike" onClick={() => onOpenEdge(edge.from_id, edge.edge_id)}>
            {names.get(edge.from_id)} · {phrasesOf(edge.type)[0].toLowerCase()} · {names.get(edge.to_id)}
          </button>
          {edge.is_hypothesis && <span className="tag hypothesis">Hypothesis</span>}
        </li>
      ))}
    </ul>
  )
  return (
    <aside className="evidence-panel" aria-label="Connections">
      <header className="panel-head">
        <div className="panel-kicker">
          <p className="kind">What connects them</p>
          <button type="button" className="icon-button close" onClick={onClose} aria-label="Close the panel">
            <Icon name="close" size={20} />
          </button>
        </div>
        <h2>
          {first.name} and {second.name}
        </h2>
        <p className="muted" data-testid="connection-summary">
          {connections.edges.length === 0
            ? `Nothing in the atlas connects them within ${connections.max_hops} steps.`
            : `${connections.direct ? 'Related directly' : 'Not related directly'}; ${between.length} ${
                between.length === 1 ? 'concept' : 'concepts'
              } in between, up to ${connections.max_hops} steps apart.`}
          {connections.truncated ? ' There are more connections than are shown.' : ''}
        </p>
      </header>

      {between.length > 0 && (
        <section aria-label="In between" className="panel-section">
          <h3>In between</h3>
          {grouped(main)}
          {rest.length > 0 && (
            <details>
              <summary>and {rest.length} more</summary>
              {grouped(rest)}
            </details>
          )}
        </section>
      )}

      {connections.edges.length > 0 && (
        <section aria-label="How" className="panel-section">
          <h3>How</h3>
          {unseen > 0 && (
            <p className="muted">
              {unseen} more {unseen === 1 ? 'is' : 'are'} switched off under Connections.
            </p>
          )}
          {listed(steps)}
          {moreSteps.length > 0 && (
            <details>
              <summary>and {moreSteps.length} more</summary>
              {listed(moreSteps)}
            </details>
          )}
        </section>
      )}
    </aside>
  )
}
