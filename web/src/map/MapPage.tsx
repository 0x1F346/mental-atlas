import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'

import { api, unwrap, type Source } from '../api/client'
import { areaCss } from '../cosmos/areas'
import { useSky } from '../cosmos/context'
import { Icon } from '../icons'
import ChapterCard, { type Ticked } from './ChapterCard'
import { CHAPTER_NAMES, CHAPTERS, chapterFrom, chaptersOf, leadsTo, nearest, shownIn, viewChapter, withoutTime } from './chapters'
import ChapterSlider from './ChapterSlider'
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
import PanelComing from './PanelComing'
import type {
  Chapter,
  Connections,
  DerivedKind,
  Evidence,
  MapDocument,
  MapHandle,
  MapRenderer,
  NodeDetail,
  Place,
  RelationshipLine,
  Spot,
} from './types'
import { useClear } from './useClear'
import { keepsEscape } from '../shell/escape'
import { MusicButton } from '../sound/Music'
import { samePlace } from './view'
import { usePhone } from '../shell/usePhone'
import { usePull } from '../shell/useSheet'
import Welcome from './Welcome'

// The one place the renderer is chosen.
const Renderer: MapRenderer = CosmosMapRenderer

/** One view of the atlas that "Back" returns to: where it was, and what was open there. */
interface Step {
  spot: Spot | null
  place: Place
  nodeId: string | null
  edgeId: string | null
  derived: { kind: DerivedKind; id: string } | null
}
const LONGEST_TRAIL = 40

const ARRIVING_POLL_MS = 2_000
const ARRIVING_TRIES = 60

interface Props {
  away?: boolean
  /** Told what the atlas holds each time it is loaded. */
  onLoaded?: (map: MapDocument) => void
  /** The two ways to begin, for an atlas with nothing in it: Ljós, and the sheet that adds. */
  onTalk?: () => void
  onAdd?: () => void
}

/**
 * The atlas. It is always there (D-135): while another page lies over it (`away`) it keeps
 * its place, what is open and its address, and is out of reach of pointer and keyboard.
 */
export default function MapPage({ away = false, onLoaded, onTalk, onAdd }: Props) {
  // The address the atlas was last at. A page laid over it has its own, which is not the atlas's.
  const location = useLocation()
  const [at, setAt] = useState(location)
  if (!away && at !== location) setAt(location)
  const params = useMemo(() => new URLSearchParams(at.search), [at.search])
  const [map, setMap] = useState<MapDocument | null>(null)
  const [sources, setSources] = useState<Source[]>([])
  const [failed, setFailed] = useState(false)
  const [filters, setFilters] = useState<Filters>(noFilters)
  // `?node=<id>` opens the map on that concept's evidence, as a chip under a reply does.
  const [, setParams] = useSearchParams()
  const [nodeId, setNodeId] = useState<string | null>(params.get('node'))
  // `&edge=<id>` opens one of that concept's relationships instead, as a tension card does.
  const [edgeId, setEdgeId] = useState<string | null>(params.get('node') ? params.get('edge') : null)
  // A pattern, tension or blind spot whose card is open in place of the evidence panel.
  const [derived, setDerived] = useState<{ kind: DerivedKind; id: string } | null>(null)
  const [node, setNode] = useState<NodeDetail | null>(null)
  const [evidence, setEvidence] = useState<Evidence | null>(null)
  // `?chapter=childhood` is the slider: only what was lived in that chapter is shown (D-121).
  const chapter = chapterFrom(params.get('chapter'))
  // The card that says when things were, in place of the evidence panel.
  const [arranging, setArranging] = useState(false)
  const [ticked, setTicked] = useState<Ticked>(new Map())
  // A second concept, chosen to see what connects it to the selected one.
  const [compareId, setCompareId] = useState<string | null>(null)
  const [connections, setConnections] = useState<Connections | null>(null)
  // After "Trace a connection", the next landmark picked becomes the second one.
  const [picking, setPicking] = useState(false)
  // Concepts found by the search box; they are lit and everything else dims.
  const [found, setFound] = useState<SearchHit[] | null>(null)
  // Connection kinds switched off: their strands and Related Runes are not shown.
  const [hiddenGroups, setHiddenGroups] = useState<Set<ConnectionGroup>>(new Set())
  // What the analysis jobs found, drawn in the sky: themes as constellations, patterns as routes.
  const [inferred, setInferred] = useState<Inferred>({ themes: true, patterns: true, markers: true })
  // Framework overlays (M29-T2): a framework's own names for kinds of concept, shown
  // beside the plain ones while it is switched on. Off each time the map is opened.
  const [frameworks, setFrameworks] = useState<Framework[]>([])
  const [lensKey, setLensKey] = useState<string | null>(null)
  // Everything was deleted: the stars are going out, and then they have gone.
  const sky = useSky()
  const [emptying, setEmptying] = useState(false)
  const [emptied, setEmptied] = useState(false)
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
  // The views before each thing that was pressed, the newest last, and the one being gone back to.
  const [trail, setTrail] = useState<Step[]>([])
  const [returnTo, setReturnTo] = useState<Spot | null>(null)
  const handle = useRef<MapHandle>(null)
  const point = useCallback((id: string | null) => handle.current?.point(id), [])
  // A constellation asked for by its address, as from under one of Ljós's replies (D-137).
  const [wanted, setWanted] = useState<string | null>(params.get('constellation'))
  // On a phone the panel is a sheet over the lower part of the sky, which can be put away.
  const phone = usePhone()
  const [folded, setFolded] = useState(phone)
  // The card of what is chosen can be pushed up there, over most of the sky.
  const [tall, setTall] = useState(false)
  const sidePane = useRef<HTMLDivElement>(null)
  const showFound = useCallback((hits: SearchHit[] | null) => {
    setFound(hits)
    // What was found is listed in the panel, so a search brings it up.
    if (hits && hits.length > 0) setFolded(false)
  }, [])
  const body = useRef<HTMLElement>(null)
  const clear = useClear(body, away)
  usePull(sidePane, phone && map !== null, { down: () => setFolded(true), up: () => setFolded(false) })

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
        const loaded = unwrap(mapResult)
        setMap(loaded)
        onLoaded?.(loaded)
        setSources(unwrap(sourceResult))
        setEmptying(false)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [version, onLoaded])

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

  const filtered = useMemo(() => (map ? hiddenLandmarks(map.landmarks, filters) : new Set<string>()), [map, filters])
  const view = useMemo(() => (map && chapter ? viewChapter(map, chapter) : null), [map, chapter])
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
  const hidden = useMemo(() => {
    if (!view) return filtered
    // What connects two concepts is shown whole, whichever chapters it runs through, and
    // what is chosen stays in sight while its card is open.
    const between = comparing ? highlightIds : null
    return new Set([...filtered, ...[...view.hidden].filter((id) => id !== nodeId && !between?.has(id))])
  }, [view, filtered, comparing, highlightIds, nodeId])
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
            .flatMap((relationship): RelationshipLine[] => {
              const line = {
                edgeId: relationship.edge_id,
                type: relationship.type,
                otherId: relationship.other.id,
                isHypothesis: relationship.is_hypothesis,
                direction: relationship.direction,
              }
              if (!chapter) return [line]
              const shown = chaptersOf(node, relationship)
              if (shown.includes(chapter)) return [line]
              // A line no chapter shows whole points to where its other end is. One that
              // another chapter shows is left to that chapter, or this would be the whole life.
              return shown.length === 0 ? [{ ...line, awayIn: CHAPTER_NAMES[leadsTo(relationship, chapter)] }] : []
            })
        : [],
    [node, nodeId, hiddenTypes, comparing, connections, chapter],
  )

  /**
   * Move the slider. What is open stays open where it is part of the new chapter too, or
   * where it is about to be (`keep`).
   */
  function slide(to: Chapter | null, keep = false) {
    if (to === chapter) return
    setParams(
      (before) => {
        const next = new URLSearchParams(before)
        if (to) next.set('chapter', to)
        else next.delete('chapter')
        // These opened the page. What is open now is no longer theirs to say.
        next.delete('node')
        next.delete('edge')
        return next
      },
      { replace: true },
    )
    if (!to || !map || comparing || keep) return
    const gone = viewChapter(map, to).hidden
    if (nodeId && gone.has(nodeId)) selectNode(null)
    if (derivedIds && [...derivedIds].some((id) => gone.has(id))) setDerived(null)
  }

  /** Slide to where a concept can be seen, when that is not here. */
  function follow(id: string) {
    const mark = map?.landmarks.find((one) => one.id === id)
    if (!chapter || !mark) return
    const chapters = shownIn(mark)
    if (!chapters.includes(chapter)) slide(nearest(chapters, chapter))
  }

  /** Keep the view as it is now, before something that was pressed changes it. */
  function remember() {
    const step: Step = { spot: handle.current?.where() ?? null, place, nodeId, edgeId, derived }
    setTrail((before) => [...before, step].slice(-LONGEST_TRAIL))
  }

  /** The view before the last thing that was pressed, with what was open there. */
  function back() {
    const step = trail.at(-1)
    if (!step) return
    setTrail(trail.slice(0, -1))
    setArranging(false)
    setCompareId(null)
    setPicking(false)
    setNodeId(step.nodeId)
    setEdgeId(step.edgeId)
    setDerived(step.derived)
    setPlace(step.place)
    if (step.spot) setReturnTo({ ...step.spot })
    else setDestination({ ...step.place })
  }

  function arrange(open: boolean) {
    selectNode(null)
    setArranging(open)
    if (open) setFolded(false)
  }

  function go(to: Place) {
    if (!samePlace(to, place) || nodeId || derived) remember()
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
    if (id && id !== nodeId) remember()
    if (id) follow(id)
    setNodeId(id)
    if (id) setFolded(false)
    setArranging(false)
    setEdgeId(null)
    setCompareId(null)
    setPicking(false)
    setDerived(null)
  }

  function selectDerived(kind: DerivedKind, id: string) {
    if (derived?.id !== id) remember()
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

  // A link to a concept that is pressed while the atlas is open, as under one of Ljós's
  // replies in his window, opens that concept here.
  const visit = at.key
  const opened = useRef(visit)
  const emptiedAt = useRef<string | null>(null)
  const live = useRef({ openQuotes, back, escape, arrive, letGo, away, setWanted, go })
  live.current = { openQuotes, back, escape, arrive, letGo, away, setWanted, go }
  useEffect(() => {
    if (opened.current === visit) return
    opened.current = visit
    const asked = params.get('node')
    if (asked) live.current.openQuotes(asked, params.get('edge'))
    const state = at.state as { universe?: boolean; emptied?: boolean } | null
    if (state?.emptied && emptiedAt.current !== visit) {
      emptiedAt.current = visit
      void live.current.letGo()
      return
    }
    live.current.arrive(params.get('arriving'))
    live.current.setWanted(params.get('constellation'))
    // The name of the app, pressed: out to the whole Universe, from wherever this was (D-139).
    if (state?.universe) live.current.go({ level: 'universe' })
    // Only a new visit is news.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visit])

  /** Coming back to the atlas: what was added while a page lay over it is read again. */
  function arrive(source: string | null) {
    if (source) setArriving(source)
    setVersion((v) => v + 1)
  }

  /**
   * Everything has just been deleted (D-180). The whole universe is looked at once more, its
   * stars go out, and only then is the atlas read again and found empty.
   */
  async function letGo() {
    setEmptying(true)
    selectNode(null)
    setTrail([])
    setFound(null)
    setFilters(noFilters())
    setPlace({ level: 'universe' })
    setDestination({ level: 'universe' })
    await sky?.fade()
    setEmptied(true)
    setVersion((v) => v + 1)
  }
  // The stars may come again once the atlas that has none of the old ones is there.
  useEffect(() => sky?.wake(), [map, failed, sky])

  /** The card, pulled down on a phone: whatever was open in it is put away. */
  function closeCard() {
    setArranging(false)
    setCompareId(null)
    setDerived(null)
    selectNode(null)
  }

  /** Escape undoes the last step: a choice being made, then the view, then whatever is open. */
  function escape() {
    if (picking) setPicking(false)
    else if (trail.length > 0) back()
    else if (arranging) setArranging(false)
    else if (nodeId || derived) selectNode(null)
    else handle.current?.up()
  }
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented || live.current.away || keepsEscape(event.target)) return
      live.current.escape()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])

  if (failed) {
    if (away) return null
    return (
      <main className="page">
        <p role="alert" className="error">
          Could not load your atlas.
        </p>
        {/* The map holds this button, and there is no map. */}
        <MusicButton whilePlaying className="glass music-corner no-print" />
      </main>
    )
  }
  // The sky is already there. Nothing is laid over it while the map is on its way.
  if (!map) return <main className="map-page" aria-busy="true" aria-hidden={away || undefined} />

  if (wanted) {
    // Gone to once the map is read. One the map no longer gathers is simply not opened.
    const asked = gather(map).constellations.find((one) => one.id === wanted)
    setWanted(null)
    if (asked) {
      const to: Place = { level: 'constellation', area: asked.area, id: asked.id }
      setPlace(to)
      setDestination({ ...to })
    }
  }

  const concepts = map.landmarks.filter((mark) => !mark.is_self).length
  const lens = lensOf(frameworks.find((framework) => framework.key === lensKey))
  // The card is there from the moment something is chosen, and fills in when its words have
  // come. The view then makes room for it at once, and moves only one time (D-156).
  const card = arranging || comparing || derived !== null || nodeId !== null
  const undated = withoutTime(map).length
  const area = place.level === 'universe' ? null : map.regions.find((region) => region.key === place.area)
  const constellation =
    place.level === 'constellation'
      ? gather(map).constellations.find(
          (one) => one.id === place.id && one.memberIds.filter((id) => !hidden.has(id)).length > 1,
        )
      : undefined

  return (
    <main className={`map-page${away ? ' away' : ''}${emptying ? ' emptying' : ''}`} ref={body} inert={away} aria-hidden={away || undefined}>
      <h1 className="visually-hidden">Your atlas</h1>
      <div ref={sidePane} className={`map-side glass${folded ? ' folded' : ''}`} data-clear="side">
        <button
          type="button"
          className="sheet-handle"
          aria-expanded={!folded}
          aria-label={folded ? 'Show the panel' : 'Put the panel away'}
          onClick={() => setFolded(!folded)}
        />
        {phone && folded && (
          <button
            type="button"
            className="icon-button peek-search"
            aria-label="Search the atlas"
            onClick={() => {
              setFolded(false)
              sidePane.current?.querySelector('input')?.focus({ preventScroll: true })
            }}
          >
            <Icon name="search" size={20} />
          </button>
        )}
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
            Universe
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
              <Icon name="constellation" size={15} />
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
          <Here
            map={map}
            hiddenIds={hidden}
            place={place}
            chapter={chapter}
            undated={undated}
            onArrange={() => arrange(true)}
            hideThemes={!inferred.themes}
            hidePatterns={!inferred.patterns}
            hideMarkers={!inferred.markers}
            onGo={go}
            onSelectNode={(id) => selectNode(id)}
            onSelectDerived={selectDerived}
            onNamed={() => setVersion((v) => v + 1)}
          />
          <nav className="map-more" aria-label="More of the atlas">
            <Link to="/atlas/patterns">Patterns</Link>
            <Link to="/atlas/unsorted">Unsorted{map.unsorted_count > 0 ? ` · ${map.unsorted_count}` : ''}</Link>
            <Link to="/atlas/noted">What Ljós noted</Link>
            <Link to="/atlas/deleted">Deleted</Link>
          </nav>
        </div>
      </div>

      {/* What is chosen opens on the right, so the list on the left keeps its room (D-132). */}
      {card && (
        <Detail tall={tall} onTall={setTall} onClose={closeCard}>
          {arranging && (
            <ChapterCard
              map={map}
              chosen={ticked}
              onChosen={setTicked}
              onChanged={() => setVersion((v) => v + 1)}
              onSelectNode={(id) => selectNode(id)}
              onClose={() => setArranging(false)}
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
          {!comparing && !evidence && nodeId && (
            <PanelComing mark={map.landmarks.find((mark) => mark.id === nodeId)} onClose={() => selectNode(null)} />
          )}
          {!comparing && evidence && nodeId && (
            <EvidencePanel
              node={edgeId ? null : node}
              evidence={evidence}
              onSelectNode={selectNode}
              onPoint={point}
              onClose={() => selectNode(null)}
              landmarks={map.landmarks}
              onApplied={applied}
              hiddenTypes={hiddenTypes}
              onCompare={() => setPicking(true)}
              lens={lens}
              colourOf={colourOf}
              chapter={chapter}
              onSlide={(to) => slide(to)}
              onPlaced={(chapters) => {
                // It is followed to where it was put, so that it is not lost from sight.
                if (chapter && chapters.length > 0 && !chapters.includes(chapter)) slide(nearest(chapters, chapter), true)
                applied(false)
              }}
            />
          )}
        </Detail>
      )}

      {trail.length > 0 && (
        <button type="button" className="map-back glass" title="Back to the view you were on (Esc)" onClick={back}>
          <Icon name="back" size={16} />
          Back
          <kbd aria-hidden="true">Esc</kbd>
        </button>
      )}

      <ChapterSlider
        map={map}
        chapter={chapter}
        onSlide={(to) => slide(to)}
        arranging={arranging}
        onArrange={() => arrange(!arranging)}
      />

      <Renderer
        document={map}
        links={view?.links}
        faintIds={view?.faint}
        everything={filters.everything}
        light={view?.light}
        era={chapter ? CHAPTERS.indexOf(chapter) : 1}
        onOpenAway={(id) => selectNode(id)}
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
        returnTo={returnTo}
        onLeave={remember}
        handle={handle}
        onArrive={setPlace}
        clear={clear}
        controls={<MusicButton className="glass" />}
        welcome={concepts === 0 && !arriving ? <Welcome emptied={emptied} onTalk={onTalk} onAdd={onAdd} /> : undefined}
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
          Choose a second rune in your universe.{' '}
          <button type="button" className="linklike" onClick={() => setPicking(false)}>
            Cancel
          </button>
        </p>
      )}
      {arriving && (
        <p className="map-hint map-arriving glass" role="status">
          <span className="arriving-star" aria-hidden="true" />
          Ljós is placing what you told him in your atlas.
        </p>
      )}
    </main>
  )
}

/** The card of what is chosen. On a phone it is a sheet that is pulled down, or pushed up to read. */
function Detail({ tall, onTall, onClose, children }: { tall: boolean; onTall: (tall: boolean) => void; onClose: () => void; children: ReactNode }) {
  const pane = useRef<HTMLDivElement>(null)
  const phone = usePhone()
  useEffect(() => () => onTall(false), [onTall])
  usePull(pane, phone, { down: onClose, leaves: true, up: tall ? undefined : () => onTall(true) })
  return (
    <div ref={pane} className={`map-detail glass${phone && tall ? ' tall' : ''}`} data-clear="detail">
      {phone && (
        <button type="button" className="sheet-grip" aria-expanded={tall} aria-label={tall ? 'Make the card smaller' : 'Make the card larger'} onClick={() => onTall(!tall)} />
      )}
      {children}
    </div>
  )
}
