import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { api, unwrap, type Source } from '../api/client'
import { NODE_TYPES, type NodeType } from '../api/generated/vocabulary'
import { Icon, typeIcon } from '../icons'
import { MAIN_TYPES, NOTICED_LABELS, TYPE_LABELS, typeColour } from './appearance'
import ConnectionPanel from './ConnectionPanel'
import DerivedPanel from './DerivedPanel'
import EvidencePanel from './EvidencePanel'
import { GOAL_CATEGORIES, labelValue, TIME_STATUSES } from './labels'
import Legend from './Legend'
import { lensOf, type Framework } from './lens'
import MapSearch, { type SearchHit } from './MapSearch'
import { CONNECTION_GROUPS, type ConnectionGroup, typesIn } from './relationships'
import SvgMapRenderer from './SvgMapRenderer'
import type {
  Connections,
  DerivedKind,
  Evidence,
  Landmark,
  MapDocument,
  MapRenderer,
  NodeDetail,
  RelationshipLine,
} from './types'

// The one place the renderer is chosen.
const Renderer: MapRenderer = SvgMapRenderer

const ARRIVING_POLL_MS = 2_000
const ARRIVING_TRIES = 60

type Noticed = keyof typeof NOTICED_LABELS
const NOTICED: Noticed[] = ['self', 'therapist', 'ai']

interface Filters {
  types: Set<NodeType>
  noticed: Set<Noticed>
  sourceId: string
  /** Time status: what the owner set, or an event's past or tentative. */
  times: Set<string>
  /** Goal categories. */
  categories: Set<string>
}

export function hiddenLandmarks(landmarks: Landmark[], filters: Filters): Set<string> {
  const hidden = new Set<string>()
  for (const mark of landmarks) {
    if (mark.is_self) continue
    const typeHidden = filters.types.size > 0 && !filters.types.has(mark.type)
    const noticedHidden =
      filters.noticed.size > 0 && !mark.noticed_by.some((who) => filters.noticed.has(who))
    const sourceHidden = filters.sourceId !== '' && !mark.source_ids.includes(filters.sourceId)
    // Like every filter, these narrow: a concept with no such label is not a match.
    const timeHidden = filters.times.size > 0 && !filters.times.has(mark.labels?.time_status ?? '')
    const categoryHidden = filters.categories.size > 0 && !filters.categories.has(mark.labels?.category ?? '')
    if (typeHidden || noticedHidden || sourceHidden || timeHidden || categoryHidden) hidden.add(mark.id)
  }
  return hidden
}

function toggle<T>(set: Set<T>, value: T): Set<T> {
  const next = new Set(set)
  if (next.has(value)) next.delete(value)
  else next.add(value)
  return next
}

export default function MapPage() {
  const [map, setMap] = useState<MapDocument | null>(null)
  const [sources, setSources] = useState<Source[]>([])
  const [failed, setFailed] = useState(false)
  const [filters, setFilters] = useState<Filters>({
    types: new Set(),
    noticed: new Set(),
    sourceId: '',
    times: new Set(),
    categories: new Set(),
  })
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
  const showFound = useCallback((hits: SearchHit[] | null) => setFound(hits), [])
  // Connection kinds switched off: their strands and Related entries are not shown.
  const [hiddenGroups, setHiddenGroups] = useState<Set<ConnectionGroup>>(new Set())
  const [moreOpen, setMoreOpen] = useState(false)
  // What the analysis jobs found, drawn over the map: themes as territories, patterns as routes.
  const [showThemes, setShowThemes] = useState(true)
  const [showPatterns, setShowPatterns] = useState(true)
  const [showMarkers, setShowMarkers] = useState(true)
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
  // On phones the filters start folded away so the map can be seen; elsewhere they always show.
  const [filtersFolded, setFiltersFolded] = useState(true)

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
  const typesPresent = useMemo(
    () => NODE_TYPES.filter((type) => map?.landmarks.some((mark) => mark.type === type)),
    [map],
  )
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
        : found
          ? new Set(found.map((hit) => hit.id))
          : null),
    [derivedIds, comparing, connections, found],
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
            }))
        : [],
    [node, nodeId, hiddenTypes, comparing, connections],
  )

  function selectNode(id: string | null, compare = false) {
    if ((compare || picking) && id && nodeId && id !== nodeId) {
      setCompareId(id)
      setEdgeId(null)
      setPicking(false)
      return
    }
    setNodeId(id)
    setEdgeId(null)
    setCompareId(null)
    setPicking(false)
    setDerived(null)
  }

  function selectDerived(kind: DerivedKind, id: string) {
    selectNode(null)
    setDerived({ kind, id })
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
  if (!map) return <main className="page" aria-busy="true" />

  const concepts = map.landmarks.filter((mark) => !mark.is_self).length
  // A filter row appears only once some concept carries that label.
  const timesPresent = TIME_STATUSES.filter((value) => map.landmarks.some((mark) => mark.labels?.time_status === value))
  const categoriesPresent = GOAL_CATEGORIES.filter((value) =>
    map.landmarks.some((mark) => mark.labels?.category === value),
  )
  const themeCount = map.territories.length
  const patternCount = map.routes.length
  const markerCount = map.markers.length
  const mainTypes = typesPresent.filter((type) => MAIN_TYPES.includes(type))
  const otherTypes = typesPresent.filter((type) => !MAIN_TYPES.includes(type))
  const otherChosen = otherTypes.filter((type) => filters.types.has(type)).length
  const lens = lensOf(frameworks.find((framework) => framework.key === lensKey))
  const typeChip = (type: NodeType) => (
    <button
      key={type}
      type="button"
      className="chip"
      aria-pressed={filters.types.has(type)}
      onClick={() => setFilters({ ...filters, types: toggle(filters.types, type) })}
    >
      <span style={{ color: typeColour(type) }}>
        <Icon name={typeIcon(type)} size={15} />
      </span>
      {TYPE_LABELS[type]}
      {lens?.terms[type] && <span className="lens-term"> · {lens.terms[type]}</span>}
    </button>
  )

  return (
    <main className="map-page">
      <div className="map-body">
        <div className="map-area">
          <Renderer
            document={map}
            hiddenIds={hidden}
            selectedNodeId={nodeId}
            compareNodeId={compareId}
            highlightIds={highlightIds}
            hideTerritories={!showThemes}
            hideRoutes={!showPatterns}
            hideMarkers={!showMarkers}
            selectedDerivedId={derived?.id ?? null}
            onSelectDerived={selectDerived}
            selectedEdgeId={edgeId}
            lines={lines}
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
              Choose a second concept on the map.{' '}
              <button type="button" className="linklike" onClick={() => setPicking(false)}>
                Cancel
              </button>
            </p>
          )}

          <section className={`map-toolbar glass${filtersFolded ? ' folded' : ''}`} aria-label="Filters">
            <MapSearch onResults={showFound} onSelect={(id) => selectNode(id)} />
            <button
              type="button"
              className="chip filters-toggle"
              aria-expanded={!filtersFolded}
              onClick={() => setFiltersFolded(!filtersFolded)}
            >
              Filters · {concepts - hidden.size} of {concepts}
            </button>
            <div className="filter-row" role="group" aria-label="Filter by type">
              <span className="filter-label">Type</span>
              {mainTypes.map(typeChip)}
              {otherTypes.length > 0 && (
                <button
                  type="button"
                  className="chip"
                  aria-expanded={moreOpen}
                  aria-controls="more-types"
                  onClick={() => setMoreOpen(!moreOpen)}
                >
                  More types{otherChosen > 0 ? ` · ${otherChosen}` : ''}
                </button>
              )}
            </div>
            {moreOpen && otherTypes.length > 0 && (
              <div id="more-types" className="filter-row more-types" role="group" aria-label="More types">
                {otherTypes.map(typeChip)}
              </div>
            )}
            <div className="filter-row" role="group" aria-label="Connections shown">
              <span className="filter-label">Connections</span>
              {CONNECTION_GROUPS.map((group) => (
                <button
                  key={group.key}
                  type="button"
                  className="chip"
                  aria-pressed={!hiddenGroups.has(group.key)}
                  onClick={() => setHiddenGroups(toggle(hiddenGroups, group.key))}
                >
                  {group.label}
                </button>
              ))}
            </div>
            {themeCount + patternCount + markerCount > 0 && (
              <div className="filter-row" role="group" aria-label="Inferred">
                <span className="filter-label">Inferred</span>
                {themeCount > 0 && (
                  <button type="button" className="chip" aria-pressed={showThemes} onClick={() => setShowThemes(!showThemes)}>
                    Themes · {themeCount}
                  </button>
                )}
                {patternCount > 0 && (
                  <button
                    type="button"
                    className="chip"
                    aria-pressed={showPatterns}
                    onClick={() => setShowPatterns(!showPatterns)}
                  >
                    Patterns · {patternCount}
                  </button>
                )}
                {markerCount > 0 && (
                  <button type="button" className="chip" aria-pressed={showMarkers} onClick={() => setShowMarkers(!showMarkers)}>
                    Tensions and blind spots · {markerCount}
                  </button>
                )}
              </div>
            )}
            {frameworks.length > 0 && (
              <div className="filter-row" role="group" aria-label="Framework terms">
                <span className="filter-label">Lens</span>
                {frameworks.map((framework) => (
                  <button
                    key={framework.key}
                    type="button"
                    className="chip"
                    aria-pressed={lensKey === framework.key}
                    onClick={() => setLensKey(lensKey === framework.key ? null : framework.key)}
                  >
                    {framework.name}
                  </button>
                ))}
              </div>
            )}
            {timesPresent.length > 0 && (
              <div className="filter-row" role="group" aria-label="Filter by time">
                <span className="filter-label">Time</span>
                {timesPresent.map((value) => (
                  <button
                    key={value}
                    type="button"
                    className="chip"
                    aria-pressed={filters.times.has(value)}
                    onClick={() => setFilters({ ...filters, times: toggle(filters.times, value) })}
                  >
                    {labelValue(value)}
                  </button>
                ))}
              </div>
            )}
            {categoriesPresent.length > 0 && (
              <div className="filter-row" role="group" aria-label="Filter goals by part of life">
                <span className="filter-label">Goals</span>
                {categoriesPresent.map((value) => (
                  <button
                    key={value}
                    type="button"
                    className="chip"
                    aria-pressed={filters.categories.has(value)}
                    onClick={() => setFilters({ ...filters, categories: toggle(filters.categories, value) })}
                  >
                    {labelValue(value)}
                  </button>
                ))}
              </div>
            )}
            <div className="filter-row">
              <div className="filter-row" role="group" aria-label="Filter by who noticed it">
                <span className="filter-label">Noticed by</span>
                <button
                  type="button"
                  className="chip"
                  aria-pressed={filters.noticed.size === 0}
                  onClick={() => setFilters({ ...filters, noticed: new Set() })}
                >
                  Anyone
                </button>
                {NOTICED.map((who) => (
                  <button
                    key={who}
                    type="button"
                    className="chip"
                    aria-pressed={filters.noticed.has(who)}
                    onClick={() => setFilters({ ...filters, noticed: toggle(filters.noticed, who) })}
                  >
                    {NOTICED_LABELS[who]}
                  </button>
                ))}
              </div>
              <label className="filter-row filter-source">
                <span className="filter-label">Source</span>
                <select value={filters.sourceId} onChange={(e) => setFilters({ ...filters, sourceId: e.target.value })}>
                  <option value="">All sources</option>
                  {sources.map((source) => (
                    <option key={source.id} value={source.id}>
                      {source.title}
                    </option>
                  ))}
                </select>
              </label>
              <span className="map-count" data-testid="map-count">
                {concepts - hidden.size} of {concepts} concepts
              </span>
              <Link to="/atlas/patterns" className="map-deleted">
                Patterns
              </Link>
              <Link to="/atlas/unsorted" className="map-deleted">
                Unsorted{map.unsorted_count > 0 ? ` · ${map.unsorted_count}` : ''}
              </Link>
              <Link to="/atlas/noted" className="map-deleted">
                What Ljós noted
              </Link>
              <Link to="/atlas/deleted" className="map-deleted">
                Deleted
              </Link>
            </div>
          </section>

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
          <Legend />
        </div>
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
          />
        )}
      </div>
    </main>
  )
}
