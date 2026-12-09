import type { ComponentType } from 'react'

import type { Schemas } from '../api/client'

export type MapDocument = Schemas['MapDocument']
export type Landmark = Schemas['Landmark']
export type Region = Schemas['Region']
export type Territory = Schemas['Territory']
export type Route = Schemas['Route']
export type Marker = Schemas['Marker']
/** What an analysis job found and the map can open: a pattern, a tension or a blind spot. */
export type DerivedKind = 'pattern' | Marker['kind']
export type NodeDetail = Schemas['NodeDetail']
export type Relationship = Schemas['RelationshipOut']
export type Evidence = Schemas['EvidenceOut']
export type EvidenceItem = Schemas['EvidenceItem']

export type Connections = Schemas['ConnectionsOut']

/** A relationship line drawn from the selected landmark to one of its neighbours. */
export interface RelationshipLine {
  edgeId: string
  type: string
  otherId: string
  isHypothesis: boolean
  /** Where the line starts, when that is not the selected landmark. */
  fromId?: string
}

export interface MapRendererProps {
  document: MapDocument
  /** Landmarks hidden by the filters. Hidden landmarks are not drawn. */
  hiddenIds: ReadonlySet<string>
  selectedNodeId: string | null
  /** A second landmark, chosen to see what connects it to the selected one. */
  compareNodeId?: string | null
  /** When given, these landmarks are lit and labelled and every other one is dimmed. */
  highlightIds?: ReadonlySet<string> | null
  /** Themes are drawn as shaded territories unless this is set. */
  hideTerritories?: boolean
  /** Patterns are drawn as routes through their steps unless this is set. */
  hideRoutes?: boolean
  /** Tensions and blind spots are marked unless this is set. */
  hideMarkers?: boolean
  /** The pattern, tension or blind spot whose card is open. */
  selectedDerivedId?: string | null
  onSelectDerived?: (kind: DerivedKind, id: string) => void
  selectedEdgeId: string | null
  /** Relationships of the selected landmark; empty until one is selected. */
  lines: RelationshipLine[]
  /** `compare` is true when the landmark was picked as a second one (shift-click). */
  onSelectNode: (id: string | null, compare?: boolean) => void
  onSelectEdge: (edgeId: string) => void
}

/**
 * The map is drawn only through this interface, so the renderer can be replaced with
 * no change to callers. The current implementation is SvgMapRenderer (D-024).
 */
export type MapRenderer = ComponentType<MapRendererProps>
