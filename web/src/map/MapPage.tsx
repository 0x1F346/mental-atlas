import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { api, unwrap, type Source } from '../api/client'
import { areaCss } from '../cosmos/areas'
import { Icon } from '../icons'
import ConnectionPanel from './ConnectionPanel'
import { gather } from './constellations'
import CosmosMapRenderer from './CosmosMapRenderer'
import DerivedPanel from './DerivedPanel'
import EvidencePanel from './EvidencePanel'
import FilterPanel, { type Inferred } from './FilterPanel'
import { type Filters, hiddenLandmarks, noFilters } from './filters'
import Here from './Here'
import { lensOf, type Framework } from './lens'
import MapSearch, { type SearchHit } from './MapSearch'
import { type ConnectionGroup, typesIn } from './relationships'
import type {
  Connections,
  DerivedKind,
  Evidence,
  MapDocument,
  MapRenderer,
  NodeDetail,
  Place,
  RelationshipLine,
} from './types'
import { useClear } from './useClear'
import { PHONE } from './view'

// The one place the renderer is chosen.
const Renderer: MapRenderer = CosmosMapRenderer

const ARRIVING_POLL_MS = 2_000
const ARRIVING_TRIES = 60

export default function MapPage() {
  const [map, setMap] = useState<MapDocument | null>(null)
  const [sources, setSources] = useState<Source[]>([])
  const [failed, setFailed] = useState(false)
  const [filters, setFilters] = useState<Filters>(noFilters)
  // `?node=<id>` opens the map on that concept's evidence, as a chip under a reply does.
  const [params] = useSearchParams()
  const [nodeId, setNodeId] = useState<string | null>(params.get('node'))
  // `&edge=<id>` opens one of that concept's relationships instead, as a tension card does.
  const [edgeId, setEdgeId] = useState<string | null>(params.get('node') ? params.get('edge') : null)
  // A pattern, tension or blind spot whose card is open in place of the evidence panel.
  const [derived, setDerived] = useState<{ kind: DerivedKind; id: string } | null>(null)
  const [node, setNode] = useState<NodeDetail | null>(null)
  const [evidence, setEvidence] = useState<Evidence | null>(null)
  // A second concept, chosen to see what connects it to the selected one.
  const [compareId, setCompareId] = useState<string | null>(null)
  const [connections, setConnections] = useState<Connections | null>(null)
  // After "See what connects this to…", the next landmark picked becomes the second one.
  const [picking, setPicking] = useState(false)
  // Concepts found by the search box; they are lit and everything else dims.
  const [found, setFound] = useState<SearchHit[] | null>(null)
  // Connection kinds switched off: their strands and Related entries are not shown.
  const [hiddenGroups, setHiddenGroups] = useState<Set<ConnectionGroup>>(new Set())
  // What the analysis jobs found, drawn in the sky: themes as constellations, patterns as routes.
  const [inferred, setInferred] = useState<Inferred>({ themes: true, patterns: true, markers: true })
  // Framework overlays (M29-T2): a framework's own names for kinds of concept, shown
  // beside the plain ones while it is switched on. Off each time the map is opened.
  const [frameworks, setFrameworks] = useState<Framework[]>([])
  const [lensKey, setLensKey] = useState<string | null>(null)
  // Bumped after an owner's change, to load the map and the panel again.
  const [version, setVersion] = useState(0)
  // `?arriving=<source id>`: the owner has just committed that source and came straight
  // here. The map is loaded again once the worker has placed what was committed.
  const [arriving, setArriving] = useState<string | null>(params.get('arriving'))
  useEffect(() => {
    if (!arriving) return
    let cancelled = false
    let tries = 0
    const timer = window.setInterval(async () => {
      tries += 1
      try {
        const source = unwrap(
          await api.GET('/api/v1/sources/{source_id}', { params: { path: { source_id: arriving } } }),
        )
        if (cancelled) return
        if (source.status === 'ready' || source.status === 'failed' || tries >= ARRIVING_TRIES) {
          setArriving(null)
          setVersion((v) => v + 1)
        }
      } catch {
        if (!cancelled && tries >= ARRIVING_TRIES) setArriving(null)
      }
    }, ARRIVING_POLL_MS)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [arriving])
  // The filters are folded away until they are wanted, so that the sky can be seen.
  const [filtersOpen, setFiltersOpen] = useState(false)
  // Where in the sky the view is, and where it has been sent. A new object sends it again.
  const [place, setPlace] = useState<Place>({ level: 'universe' })
  const [destination, setDestination] = useState<Place | null>(null)
  // On a phone the panel is a sheet over the lower part of the sky, which can be put away.
  const [folded, setFolded] = useState(() => window.innerWidth <= PHONE)
  const showFound = useCallback((hits: SearchHit[] | null) => {
    setFound(hits)
    // What was found is listed in the panel, so a search brings it up.
    if (hits && hits.length > 0) setFolded(false)
  }, [])
  const body = useRef<HTMLElement>(null)
  const clear = useClear(body)

  useEffect(() => {
    let cancelled = false
    // The map works without overlays: a failure here only leaves the lens row out.
    api
      .GET('/api/v1/overlays')
      .then((result) => !cancelled && setFrameworks(result.data?.frameworks ?? []))
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    Promise.all([api.GET('/api/v1/map'), api.GET('/api/v1/sources')])
      .then(([mapResult, sourceResult]) => {
        if (cancelled) return
        setMap(unwrap(mapResult))
        setSources(unwrap(sourceResult))
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [version])

  // The selected concept's neighbours, and the quotes behind whatever is selected.
  useEffect(() => {
    let cancelled = false
    async function load() {
      if (!nodeId) {
        setNode(null)
        setEvidence(null)
        return
      }
      const path = { node_id: nodeId }
      const detail = unwrap(await api.GET('/api/v1/nodes/{node_id}', { params: { path } }))
      const quotes = edgeId
        ? unwrap(await api.GET('/api/v1/edges/{edge_id}/evidence', { params: { path: { edge_id: edgeId } } }))
        : unwrap(await api.GET('/api/v1/nodes/{node_id}/evidence', { params: { path } }))
      if (cancelled) return
      setNode(detail)
      setEvidence(quotes)
    }
    load().catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [nodeId, edgeId, version])

  useEffect(() => {
    let cancelled = false
    // An answer for an earlier pair is ignored below, so nothing needs clearing here.
    if (!nodeId || !compareId) return
    api
      .GET('/api/v1/connections', { params: { query: { first: nodeId, second: compareId } } })
      .then((result) => !cancelled && setConnections(unwrap(result)))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [nodeId, compareId, version])

  const hidden = useMemo(() => (map ? hiddenLandmarks(map.landmarks, filters) : new Set<string>()), [map, filters])
  const homes = useMemo(() => new Map(map?.landmarks.map((mark) => [mark.id, areaCss(mark.life_area)])), [map])
  const colourOf = (id: string) => homes.get(id)
  const hiddenTypes = useMemo(() => typesIn(hiddenGroups), [hiddenGroups])
  const comparing = connections !== null && connections.first.id === nodeId && connections.second.id === compareId
  const derivedIds = useMemo(() => {
    if (!derived || !map) return null
    const ids =
      derived.kind === 'pattern'
        ? map.routes.find((route) => route.id === derived.id)?.step_ids
        : map.markers.find((marker) => marker.id === derived.id)?.node_ids
    return ids ? new Set(ids) : null
  }, [derived, map])
  const highlightIds = useMemo(
    () =>
      derivedIds ??
      (comparing && connections
        ? new Set([connections.first.id, connections.second.id, ...connections.between.map((item) => item.id)])
        : // What was found is lit until one thing is chosen, which lights its own neighbours.
          found && !nodeId
          ? new Set(found.map((hit) => hit.id))
          : null),
    [derivedIds, comparing, connections, found, nodeId],
  )
  const lines: RelationshipLine[] = useMemo(
    () =>
      comparing && connections
        ? connections.edges
            .filter((edge) => !hiddenTypes.has(edge.type))
            .map((edge) => ({
              edgeId: edge.edge_id,
              type: edge.type,
              fromId: edge.from_id,
              otherId: edge.to_id,
              isHypothesis: edge.is_hypothesis,
            }))
        : node && node.id === nodeId
        ? node.relationships
            .filter((relationship) => !hiddenTypes.has(relationship.type))
            .map((relationship) => ({
            edgeId: relationship.edge_id,
            type: relationship.type,
            otherId: relationship.other.id,
            isHypothesis: relationship.is_hypothesis,
            direction: relationship.direction,
            }))
        : [],
    [node, nodeId, hiddenTypes, comparing, connections],
  )

  function go(to: Place) {
    selectNode(null)
    setPlace(to)
    setDestination({ ...to })
  }

  function selectNode(id: string | null, compare = false) {
    if ((compare || picking) && id && nodeId && id !== nodeId) {
      setCompareId(id)
      setEdgeId(null)
      setPicking(false)
      return
    }
    setNodeId(id)
    if (id) setFolded(false)
    setEdgeId(null)
    setCompareId(null)
    setPicking(false)
    setDerived(null)
  }

  function selectDerived(kind: DerivedKind, id: string) {
    selectNode(null)
    setDerived({ kind, id })
    setFolded(false)
  }

  /** From a card: the quotes behind a concept, or behind one of its relationships. */
  function openQuotes(id: string, edge?: string | null) {
    selectNode(id)
    setEdgeId(edge ?? null)
  }

  function applied(gone: boolean) {
    if (gone && edgeId) setEdgeId(null)
    else if (gone) selectNode(null)
    setVersion((v) => v + 1)
  }

  if (failed) {
    return (
      <main className="page">
        <p role="alert" className="error">
          Could not load the map.
        </p>
      </main>
    )
  }
  // The sky is already there. Nothing is laid over it while the map is on its way.
  if (!map) return <main className="map-page" aria-busy="true" />

  const concepts = map.landmarks.filter((mark) => !mark.is_self).length
  const lens = lensOf(frameworks.find((framework) => framework.key === lensKey))
  const card = comparing || derived !== null || (evidence !== null && nodeId !== null)
  const area = place.level === 'universe' ? null : map.regions.find((region) => region.key === place.area)
  const constellation =
    place.level === 'constellation' ? gather(map).constellations.find((one) => one.id === place.id) : undefined

  return (
    <main className="map-page" ref={body}>
      <h1 className="visually-hidden">Your atlas</h1>
      <div className={`map-side glass${folded ? ' folded' : ''}`} data-clear="side">
        <button
          type="button"
          className="sheet-handle"
          aria-expanded={!folded}
          aria-label={folded ? 'Show the panel' : 'Put the panel away'}
          onClick={() => setFolded(!folded)}
        />
        <div className="map-tools">
          <MapSearch onResults={showFound} onSelect={(id) => selectNode(id)} colourOf={colourOf} />
          <button
            type="button"
            className="chip filters-toggle"
            aria-expanded={filtersOpen}
            aria-controls="map-filters"
            onClick={() => {
              setFiltersOpen(!filtersOpen)
              setFolded(false)
            }}
          >
            <Icon name="filter" size={15} />
            Filters<span className="filters-count"> · {concepts - hidden.size} of {concepts}</span>
          </button>
        </div>
        <nav className="crumbs" aria-label="Where you are">
          <button type="button" aria-current={place.level === 'universe' ? 'location' : undefined} onClick={() => go({ level: 'universe' })}>
            Whole sky
          </button>
          {area && (
            <button
              type="button"
              aria-current={place.level === 'area' ? 'location' : undefined}
              style={{ color: areaCss(area.key) }}
              onClick={() => go({ level: 'area', area: area.key })}
            >
              {area.name}
            </button>
          )}
          {area && constellation && place.level === 'constellation' && (
            <button type="button" aria-current="location" onClick={() => go(place)}>
              {inferred.themes ? constellation.name : constellation.plainName}
            </button>
          )}
        </nav>
        <div className="map-scroll">
          {filtersOpen && (
            <FilterPanel
              map={map}
              sources={sources}
              filters={filters}
              onFilters={setFilters}
              hiddenGroups={hiddenGroups}
              onHiddenGroups={setHiddenGroups}
              inferred={inferred}
              onInferred={setInferred}
              frameworks={frameworks}
              lens={lens}
              lensKey={lensKey}
              onLens={setLensKey}
              shown={concepts - hidden.size}
              total={concepts}
            />
          )}
          {comparing && connections && (
            <ConnectionPanel
              connections={connections}
              hiddenTypes={hiddenTypes}
              onSelectNode={(id) => selectNode(id)}
              onOpenEdge={(fromId, id) => {
                setCompareId(null)
                setNodeId(fromId)
                setEdgeId(id)
              }}
              onClose={() => setCompareId(null)}
              colourOf={colourOf}
            />
          )}
          {derived && (
            <DerivedPanel kind={derived.kind} id={derived.id} onOpen={openQuotes} onClose={() => setDerived(null)} />
          )}
          {!comparing && evidence && nodeId && (
            <EvidencePanel
              node={edgeId ? null : node}
              evidence={evidence}
              onSelectNode={selectNode}
              onSelectEdge={setEdgeId}
              onClose={() => selectNode(null)}
              landmarks={map.landmarks}
              onApplied={applied}
              hiddenTypes={hiddenTypes}
              onCompare={() => setPicking(true)}
              lens={lens}
              colourOf={colourOf}
            />
          )}
          {!card && (
            <>
              <Here
                map={map}
                hiddenIds={hidden}
                place={place}
                hideThemes={!inferred.themes}
                hidePatterns={!inferred.patterns}
                hideMarkers={!inferred.markers}
                onGo={go}
                onSelectNode={(id) => selectNode(id)}
                onSelectDerived={selectDerived}
              />
              <nav className="map-more" aria-label="More of the atlas">
                <Link to="/atlas/patterns">Patterns</Link>
                <Link to="/atlas/unsorted">Unsorted{map.unsorted_count > 0 ? ` · ${map.unsorted_count}` : ''}</Link>
                <Link to="/atlas/noted">What Ljós noted</Link>
                <Link to="/atlas/deleted">Deleted</Link>
              </nav>
            </>
          )}
        </div>
      </div>

      <Renderer
        document={map}
        hiddenIds={hidden}
        selectedNodeId={nodeId}
        compareNodeId={compareId}
        highlightIds={highlightIds}
        hideTerritories={!inferred.themes}
        hideRoutes={!inferred.patterns}
        hideMarkers={!inferred.markers}
        selectedDerivedId={derived?.id ?? null}
        onSelectDerived={selectDerived}
        selectedEdgeId={edgeId}
        lines={lines}
        destination={destination}
        onArrive={setPlace}
        clear={clear}
        onSelectNode={selectNode}
        onSelectEdge={(id) => {
          if (comparing && connections) {
            // A strand between two concepts: open it from the concept it starts at.
            const edge = connections.edges.find((item) => item.edge_id === id)
            if (edge) setNodeId(edge.from_id)
            setCompareId(null)
          }
          setEdgeId(id)
        }}
      />
      {picking && (
        <p className="map-hint glass" role="status">
          Choose a second concept in the sky.{' '}
          <button type="button" className="linklike" onClick={() => setPicking(false)}>
            Cancel
          </button>
        </p>
      )}
      {arriving ? (
        <p className="map-empty glass" role="status">
          Ljós is putting what you told him on the map.
        </p>
      ) : (
        concepts === 0 && (
          <p className="map-empty glass">
            Nothing on the map yet. <Link to="/sources">Add a source</Link> to begin.
          </p>
        )
      )}
    </main>
  )
}
