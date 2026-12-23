import { useMemo } from 'react'

import { STATUS_LABELS, TYPE_LABELS, typeColour } from '../map/appearance'
import { layout, SIZE } from './layout'
import type { NetworkRendererProps } from './types'

const LABELLED = 14

/** Concepts as dots and relationships as lines. A hypothesis is dashed, and its name says so. */
export default function SvgNetworkRenderer({ network, selectedId, onSelect }: NetworkRendererProps) {
  const placed = useMemo(
    () =>
      layout(
        network.nodes.map((node) => node.id),
        network.edges.map((edge) => ({ from: edge.from_id, to: edge.to_id })),
      ),
    [network],
  )
  const near = useMemo(() => {
    const ids = new Set<string>()
    if (!selectedId) return ids
    for (const edge of network.edges) {
      if (edge.from_id === selectedId) ids.add(edge.to_id)
      if (edge.to_id === selectedId) ids.add(edge.from_id)
    }
    return ids
  }, [network, selectedId])
  // The nodes come with the most behind them first: those carry a name until one is chosen.
  const named = new Set(network.nodes.slice(0, LABELLED).map((node) => node.id))
  const most = Math.max(1, ...network.nodes.map((node) => node.evidence_count))

  return (
    <svg
      className="network-svg"
      viewBox={`0 0 ${SIZE} ${SIZE}`}
      role="group"
      aria-label="Network of concepts"
      onClick={() => onSelect(null)}
    >
      <g aria-hidden="true">
        {network.edges.map((edge) => {
          const from = placed.get(edge.from_id)
          const to = placed.get(edge.to_id)
          if (!from || !to) return null
          const lit = selectedId !== null && (edge.from_id === selectedId || edge.to_id === selectedId)
          const classes = ['network-edge', edge.is_hypothesis ? 'hypothesis' : '', lit ? 'lit' : ''].join(' ').trim()
          return <line key={edge.edge_id} className={classes} x1={from.x} y1={from.y} x2={to.x} y2={to.y} />
        })}
      </g>
      {network.nodes.map((node) => {
        const at = placed.get(node.id)
        if (!at) return null
        const selected = node.id === selectedId
        const dimmed = selectedId !== null && !selected && !near.has(node.id)
        const radius = 7 + 11 * Math.sqrt(node.evidence_count / most)
        const label = `${TYPE_LABELS[node.type]}: ${node.name} (${STATUS_LABELS[node.status].toLowerCase()})`
        const classes = ['network-node', node.is_hypothesis ? 'hypothesis' : '', selected ? 'selected' : '', dimmed ? 'dimmed' : '']
          .join(' ')
          .trim()
        return (
          <g
            key={node.id}
            className={classes}
            role="button"
            tabIndex={0}
            aria-label={label}
            aria-pressed={selected}
            onClick={(event) => {
              event.stopPropagation()
              onSelect(selected ? null : node.id)
            }}
            onKeyDown={(event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault()
                onSelect(selected ? null : node.id)
              }
            }}
          >
            <circle cx={at.x} cy={at.y} r={radius} fill={typeColour(node.type)} />
            {(selected || near.has(node.id) || (selectedId === null && named.has(node.id))) && (
              <text x={at.x} y={at.y - radius - 6} textAnchor="middle" aria-hidden="true">
                {node.name}
                {node.is_hypothesis ? ' (hypothesis)' : ''}
              </text>
            )}
          </g>
        )
      })}
    </svg>
  )
}
