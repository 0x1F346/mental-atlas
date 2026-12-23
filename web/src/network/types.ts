import type { ComponentType } from 'react'

import type { Schemas } from '../api/client'

export type Network = Schemas['NetworkOut']
export type NetworkNode = Schemas['NetworkNode']
export type NetworkEdge = Schemas['NetworkEdge']

export interface NetworkRendererProps {
  network: Network
  selectedId: string | null
  onSelect: (id: string | null) => void
}

/**
 * The network is drawn only through this interface, as the map is through
 * `MapRenderer`, so the drawing can be replaced with no change to the page.
 */
export type NetworkRenderer = ComponentType<NetworkRendererProps>
