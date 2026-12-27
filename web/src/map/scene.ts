// What the sky shows for the props it was given: who is there, what joins them, what is
// lit. Worked out once for each change and then only read, so drawing a frame is cheap.
import type { LifeArea } from '../api/generated/vocabulary'
import { newestMention, fadeOf } from './appearance'
import { figure } from './constellations'
import { layoutSky, type SkyConstellation, type SkyEcho, type SkyMap, type SkyRune } from './layout'
import type { Landmark, Link, MapDocument, MapRendererProps, Marker, RelationshipLine, Route } from './types'

/** Relationship types drawn as a clash: dashed, in the clash colour. */
const CLASH_TYPES: ReadonlySet<string> = new Set(['CONFLICTS_WITH', 'BLOCKS'])

export interface ShownConstellation extends SkyConstellation {
  /** Its runes that are shown now. */
  shown: SkyRune[]
  label: string
  /** A theme nobody has stated: it carries its label wherever its name is. */
  guess: boolean
  lines: { a: SkyRune; b: SkyRune; guess: boolean }[]
  /** 0 to 1: less than 1 once most of what it holds is over. */
  strength: number
}

export interface Thread {
  line: RelationshipLine
  from: SkyRune
  to: SkyRune
  /** The end that is not the selected rune. */
  other: SkyRune
  clash: boolean
  guess: boolean
  /** The chapter the other end lives in, when it is not this one. */
  away: string | null
}

export interface ShownRoute {
  route: Route
  steps: SkyRune[]
}

export interface ShownMarker {
  marker: Marker
  runes: SkyRune[]
}

export interface Scene {
  sky: SkyMap
  runes: SkyRune[]
  echoes: SkyEcho[]
  constellations: ShownConstellation[]
  /** Every shown rune by id. */
  byId: ReadonlyMap<string, SkyRune>
  constellationOf: ReadonlyMap<string, ShownConstellation>
  threads: Thread[]
  routes: ShownRoute[]
  markers: ShownMarker[]
  /** Runes the eye should be on. Null when nothing is set apart. */
  lit: ReadonlySet<string> | null
  faint: ReadonlySet<string>
  /** 0 to 1 for each rune: less than 1 for what is over. */
  strength: ReadonlyMap<string, number>
  /** Runes drawn only once their part of life is gone into, so that a full one stays readable. */
  held: ReadonlySet<string>
  /** 0 (just mentioned) to 1 (unmentioned for months), for each rune. */
  fade: ReadonlyMap<string, number>
  light: ReadonlyMap<LifeArea, number>
  selected: SkyRune | null
  compared: SkyRune | null
  selectedEdgeId: string | null
  derivedId: string | null
  /** Words stand in the middle of it, where the name of that part of life would be. */
  welcoming: boolean
  /** The route that is open, if one is. */
  route: ShownRoute | null
}

const NOTHING: ReadonlySet<string> = new Set()

export function buildScene(props: MapRendererProps, tall: boolean): Scene {
  const map: MapDocument = props.document
  const sky = layoutSky(map, tall)
  const { hiddenIds } = props
  const runes = [...sky.runes.values()].filter((rune) => !hiddenIds.has(rune.id))
  const byId = new Map(runes.map((rune) => [rune.id, rune]))
  const links: readonly Link[] = props.links ?? map.links
  const inside = new Map<string, Link[]>()
  for (const link of links) {
    const a = byId.get(link.from_id)
    const b = byId.get(link.to_id)
    if (!a || !b || !a.constellation || a.constellation !== b.constellation) continue
    inside.set(a.constellation, [...(inside.get(a.constellation) ?? []), link])
  }

  const strength = new Map(runes.map((rune) => [rune.id, strengthOf(rune.mark, props.everything)]))

  const constellations = sky.constellations.flatMap((one): ShownConstellation[] => {
    const shown = one.memberIds.flatMap((id) => byId.get(id) ?? [])
    // One rune on its own is a rune, not a constellation.
    if (shown.length < 2) return []
    const named = one.theme !== null && !props.hideTerritories
    const drawn = figure(
      shown.map((rune) => rune.id),
      inside.get(one.id) ?? [],
      (id) => byId.get(id),
    )
    return [
      {
        ...one,
        shown,
        label: named ? one.name : one.plainName,
        guess: named && one.theme?.status !== 'stated',
        strength: !props.everything && shown.filter((rune) => rune.mark.over).length * 2 > shown.length ? OVER : 1,
        lines: drawn.flatMap((link) => {
          const a = byId.get(link.from_id)
          const b = byId.get(link.to_id)
          return a && b ? [{ a, b, guess: link.is_hypothesis }] : []
        }),
      },
    ]
  })

  const selected = props.selectedNodeId ? (byId.get(props.selectedNodeId) ?? null) : null
  const threads = selected
    ? props.lines.flatMap((line): Thread[] => {
        const start = line.fromId ? byId.get(line.fromId) : selected
        // The far end of a line into another chapter is hidden here, but has its place.
        const end = byId.get(line.otherId) ?? (line.awayIn ? sky.runes.get(line.otherId) : undefined)
        if (!start || !end || start === end) return []
        const [from, to] = line.direction === 'in' ? [end, start] : [start, end]
        return [
          {
            line,
            from,
            to,
            other: end === selected ? start : end,
            clash: CLASH_TYPES.has(line.type),
            guess: line.isHypothesis,
            away: line.awayIn ?? null,
          },
        ]
      })
    : []

  // A pattern is drawn only while every step is there; a marker only while what it rests on is.
  const routes = props.hideRoutes
    ? []
    : map.routes.flatMap((route): ShownRoute[] => {
        const steps = route.step_ids.flatMap((id) => byId.get(id) ?? [])
        return steps.length === route.step_ids.length && steps.length > 1 ? [{ route, steps }] : []
      })
  const markers = props.hideMarkers
    ? []
    : map.markers.flatMap((marker): ShownMarker[] => {
        const found = marker.node_ids.flatMap((id) => byId.get(id) ?? [])
        return found.length === marker.node_ids.length && found.length > 0 ? [{ marker, runes: found }] : []
      })

  const newest = newestMention(map.landmarks)
  const lit = props.highlightIds ?? (selected ? new Set([selected.id, ...threads.map((thread) => thread.other.id)]) : null)
  const compared = props.compareNodeId ? (byId.get(props.compareNodeId) ?? null) : null
  return {
    sky,
    runes,
    byId,
    echoes: sky.echoes.filter((echo) => byId.has(echo.of.id)),
    constellations,
    constellationOf: new Map(constellations.flatMap((one) => one.shown.map((rune) => [rune.id, one] as const))),
    threads,
    routes,
    markers,
    lit,
    faint: props.faintIds ?? NOTHING,
    strength,
    held: props.everything ? NOTHING : heldBack(runes, new Set([...(lit ?? []), ...(compared ? [compared.id] : [])])),
    fade: new Map(runes.map((rune) => [rune.id, fadeOf(rune.mark.last_seen_at, newest)])),
    light: new Map(sky.areas.map((area) => [area.key, props.light?.[area.key] ?? area.light])),
    selected,
    compared,
    welcoming: Boolean(props.welcome),
    selectedEdgeId: props.selectedEdgeId,
    derivedId: props.selectedDerivedId ?? null,
    route: routes.find((one) => one.route.id === props.selectedDerivedId) ?? null,
  }
}

/** How strongly what is over is drawn, and an event that has happened (D-080, D-145). */
const OVER = 0.3
const HAPPENED = 0.6

/** The atlas shows now: what is past or resolved steps back, unless everything is asked for. */
function strengthOf(mark: Landmark, everything = false): number {
  if (everything) return 1
  if (mark.over) return OVER
  return mark.labels?.time_status === 'past' ? HAPPENED : 1
}

/** From far away a part of life shows at least this many runes, if it has them. */
const FROM_AFAR = 24

/**
 * In a full part of life, what was said only once waits until the owner goes there
 * (D-154). The ones that came up most, and then most lately, are always drawn, so that
 * one long first session does not leave it empty; so is what they are looking at (`wanted`).
 */
function heldBack(runes: readonly SkyRune[], wanted: ReadonlySet<string>): Set<string> {
  const byArea = new Map<LifeArea, SkyRune[]>()
  for (const rune of runes) byArea.set(rune.area, [...(byArea.get(rune.area) ?? []), rune])
  const held = [...byArea.values()].flatMap((there) =>
    there
      .sort(
        (a, b) =>
          b.mark.evidence_count - a.mark.evidence_count ||
          (b.mark.last_seen_at ?? '').localeCompare(a.mark.last_seen_at ?? ''),
      )
      .slice(FROM_AFAR)
      .filter((rune) => rune.mark.evidence_count <= 1 && !rune.mark.is_self && !wanted.has(rune.id)),
  )
  return new Set(held.map((rune) => rune.id))
}

/** How large a rune is drawn, from how often it has come up. */
export function massOf(rune: Pick<SkyRune, 'mark'>): number {
  return rune.mark.is_self ? 3.4 : Math.min(3.6, Math.sqrt(Math.max(1, rune.mark.evidence_count)))
}

/** The half-width of a rune's carved mark, in pixels, once it is close enough to read. */
export function glyphRadius(rune: Pick<SkyRune, 'mark'>, phone: boolean): number {
  return (9.5 + massOf(rune) * 2.4) * (phone ? 0.84 : 1)
}
