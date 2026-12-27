import type { ComponentType, ReactNode, Ref } from 'react'

import type { Schemas } from '../api/client'
import type { LifeArea } from '../api/generated/vocabulary'

export type MapDocument = Schemas['MapDocument']
export type Landmark = Schemas['Landmark']
export type Region = Schemas['Region']
export type Link = Schemas['Link']
export type Chapter = Schemas['Chapter']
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
  /** 'in' when the relationship runs towards the selected landmark. */
  direction?: 'in' | 'out'
  /** The other end lives in another chapter, named here, and is not drawn in this one. */
  awayIn?: string
}

/** A place in the sky, from the whole of it down to one constellation. */
export type Place =
  | { level: 'universe' }
  | { level: 'area'; area: LifeArea }
  | { level: 'constellation'; area: LifeArea; id: string }

/** A view of the sky that can be gone back to exactly: where it was looked at from, and what that place is. */
export interface Spot {
  x: number
  y: number
  s: number
  place: Place
}

/** What the page may ask of the map that is drawn. */
export interface MapHandle {
  /** The view as it is now. Null before anything is drawn. */
  where: () => Spot | null
  /** One step back out. False when the whole sky is already in view. */
  up: () => boolean
  /** Lights a rune as if the pointer rested on it, wherever it is; null lets it go. */
  point: (id: string | null) => void
}

/** The part of the window the map may use, in pixels from each side. */
export interface Clear {
  left: number
  top: number
  right: number
  bottom: number
}

export interface MapRendererProps {
  /** What stands in the middle of a universe with nothing in it. */
  welcome?: ReactNode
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
  /** The connections that draw the constellations. All of the document's when left out. */
  links?: readonly Link[]
  /** Landmarks drawn more quietly: nothing says when in a life they belong. */
  faintIds?: ReadonlySet<string>
  /** What is over is drawn as brightly as what is not (D-145). */
  everything?: boolean
  /** How lit each life area is, when that is not what the document says. */
  light?: Partial<Record<LifeArea, number>>
  /** Somewhere to go. A new object moves the view, even to where it has been before. */
  destination?: Place | null
  /** A view to go back to. A new object moves the view, even to where it has been before. */
  returnTo?: Spot | null
  /** Called before the map itself goes somewhere because something on it was pressed. */
  onLeave?: () => void
  /** How the page asks where the view is. */
  handle?: Ref<MapHandle>
  /** Called when the view has come to another place, however it got there. */
  onArrive?: (place: Place) => void
  /** Called with a landmark that is not in this chapter, to go to where it is. */
  onOpenAway?: (id: string) => void
  /** How far along a life the map is, from 0. The far stars slide as it changes. */
  era?: number
  /** The part of the window no panel covers. The whole frame when left out. */
  clear?: Clear
  /** Drawn above the zoom buttons. */
  controls?: ReactNode
}

/**
 * The map is drawn only through this interface, so the renderer can be replaced with
 * no change to callers. The current implementation is CosmosMapRenderer (D-120).
 */
export type MapRenderer = ComponentType<MapRendererProps>
