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

/** The concepts in between, under their type, in the order the API gave them (nearest first). */
export function byType(nodes: Summary[]): [Summary['type'], Summary[]][] {
  const groups = new Map<Summary['type'], Summary[]>()
  for (const node of nodes) groups.set(node.type, [...(groups.get(node.type) ?? []), node])
  return [...groups.entries()]
}

/** What lies between two concepts: the concepts on the way and the relationships used. */
export default function ConnectionPanel({ connections, hiddenTypes, onSelectNode, onOpenEdge, onClose, colourOf }: Props) {
  const { first, second, between } = connections
  const names = new Map([first, second, ...between].map((node) => [node.id, node.name]))
  const edges = connections.edges.filter((edge) => !hiddenTypes.has(edge.type))
  const unseen = connections.edges.length - edges.length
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
    </button>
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
          {byType(between).map(([type, nodes]) => (
            <div key={type} className="related-group">
              <h4>{TYPE_LABELS[type]}</h4>
              <ul>
                {nodes.map((node) => (
                  <li key={node.id}>{chip(node)}</li>
                ))}
              </ul>
            </div>
          ))}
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
          <ul className="connection-steps">
            {edges.map((edge) => (
              <li key={edge.edge_id}>
                <button type="button" className="linklike" onClick={() => onOpenEdge(edge.from_id, edge.edge_id)}>
                  {names.get(edge.from_id)} · {phrasesOf(edge.type)[0].toLowerCase()} · {names.get(edge.to_id)}
                </button>
                {edge.is_hypothesis && <span className="tag hypothesis">Hypothesis</span>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </aside>
  )
}
