import type { Schemas } from '../api/client'
import type { NodeType } from '../api/generated/vocabulary'

export type Framework = Schemas['FrameworkOut']

/** A framework switched on over the map: its name and what it calls each kind of concept. */
export interface Lens {
  name: string
  terms: Partial<Record<NodeType, string>>
}

export function lensOf(framework: Framework | undefined): Lens | null {
  if (!framework) return null
  return { name: framework.name, terms: Object.fromEntries(framework.terms.map((item) => [item.node_type, item.term])) }
}
