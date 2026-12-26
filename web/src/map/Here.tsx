import type { CSSProperties, ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { areaCss } from '../cosmos/areas'
import { Icon, typeIcon } from '../icons'
import AskLjos from '../ljos/AskLjos'
import Hint from '../shell/Hint'
import { TYPE_LABELS } from './appearance'
import { gather } from './constellations'
import ConstellationWords from './ConstellationWords'
import { labelValue } from './labels'
import Legend from './Legend'
import { CHAPTER_NAMES } from './chapters'
import type { Chapter, DerivedKind, Landmark, MapDocument, Place } from './types'

interface Props {
  map: MapDocument
  /** Runes that are not shown now, so that the lists say what the sky does. */
  hiddenIds: ReadonlySet<string>
  place: Place
  /** The chapter that is open; null for the whole life. */
  chapter?: Chapter | null
  /** How many runes have no time yet. */
  undated?: number
  onArrange?: () => void
  hideThemes: boolean
  hidePatterns: boolean
  hideMarkers: boolean
  onGo: (place: Place) => void
  onSelectNode: (id: string) => void
  onSelectDerived: (kind: DerivedKind, id: string) => void
  /** The owner named a constellation or wrote on it: the map is read again. */
  onNamed?: () => void
}

const WORTH_A_LOOK = 6

const DERIVED_NAMES: Record<DerivedKind, string> = { pattern: 'Pattern', tension: 'Tension', blind_spot: 'Blind spot' }
/** What each kind is, said when one is pointed at. */
const DERIVED_SAYS: Record<DerivedKind, string> = {
  pattern: 'A pattern: the same steps, in the same order, more than once.',
  tension: 'A tension: two things that pull against each other.',
  blind_spot: 'A blind spot: something others have said about you that you have not said yourself.',
}
const WORTH_SAYS =
  'Things worked out from your atlas that nobody said in so many words: patterns, tensions and blind spots. Each is a guess. Open one to see what it rests on, and to judge it yourself.' 

function count(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`
}

function Guess() {
  return <span className="tag hypothesis">Hypothesis</span>
}

interface RowProps {
  children: ReactNode
  onClick: () => void
  colour?: string
  /** What this kind of thing is, said when the row is pointed at. */
  title?: string
}

function Row({ children, onClick, colour, title }: RowProps) {
  return (
    <li>
      <button type="button" className="here-row" style={{ '--c': colour } as CSSProperties} title={title} onClick={onClick}>
        {children}
      </button>
    </li>
  )
}

function RuneRow({ mark, onSelect }: { mark: Landmark; onSelect: (id: string) => void }) {
  return (
    <Row colour={areaCss(mark.life_area)} onClick={() => onSelect(mark.id)}>
      <span className="here-glyph">
        <Icon name={typeIcon(mark.type)} size={18} />
      </span>
      <span className="here-name">
        <span className="visually-hidden">{TYPE_LABELS[mark.type]}: </span>
        {mark.name}
      </span>
      {mark.over && <span className="here-over">{labelValue(mark.over)}</span>}
      {mark.is_hypothesis && <Guess />}
      <span className="here-count" title={`Said ${count(mark.evidence_count, 'time', 'times')}`}>
        {mark.evidence_count}
      </span>
    </Row>
  )
}

/**
 * What is in front of you, as a list: the parts of a life, the constellations in one of
 * them, or the runes of one constellation. It says the same as the sky, for reading
 * rather than looking, and is how the sky is reached without a pointer.
 */
export default function Here(props: Props) {
  const { map, hiddenIds, place, chapter = null, undated = 0, onArrange, hideThemes, onGo, onSelectNode, onSelectDerived } = props
  const { constellations } = gather(map)
  const shown = map.landmarks.filter((mark) => !hiddenIds.has(mark.id))
  const byId = new Map(shown.map((mark) => [mark.id, mark]))
  const area = place.level === 'universe' ? null : map.regions.find((region) => region.key === place.area)
  const runes = area ? shown.filter((mark) => mark.life_area === area.key) : shown.filter((mark) => !mark.is_self)
  const here = constellations
    .map((one) => ({ ...one, runes: one.memberIds.flatMap((id) => byId.get(id) ?? []) }))
    .filter((one) => one.runes.length > 1 && (!area || one.area === area.key))
  const nameOf = (one: (typeof here)[number]) => (hideThemes ? one.plainName : one.name)
  const guessed = (one: (typeof here)[number]) => !hideThemes && one.theme !== null && one.theme.status !== 'stated'

  const inside = place.level === 'constellation' ? here.find((one) => one.id === place.id) : undefined
  const within = new Set((inside?.runes ?? runes).map((mark) => mark.id))
  const derived: { kind: DerivedKind; id: string; name: string; guess: boolean }[] = [
    ...(props.hidePatterns ? [] : map.routes)
      .filter((route) => route.step_ids.every((id) => byId.has(id)) && route.step_ids.some((id) => within.has(id)))
      .map((route) => ({ kind: 'pattern' as const, id: route.id, name: route.name, guess: route.is_hypothesis })),
    ...(props.hideMarkers ? [] : map.markers)
      .filter((marker) => marker.node_ids.every((id) => byId.has(id)) && marker.node_ids.some((id) => within.has(id)))
      .map((marker) => ({ kind: marker.kind, id: marker.id, name: marker.name, guess: marker.is_hypothesis })),
  ]

  const when = chapter ? `, ${CHAPTER_NAMES[chapter].toLowerCase()}` : ''
  // Said where the rune would be missed: in a chapter that does not show it, or shows it quietly.
  const waiting = chapter !== null && undated > 0 && (
    <p className="here-undated">
      {chapter === 'adulthood'
        ? `The quieter ones have no time yet. `
        : `${count(undated, 'rune has', 'runes have')} no time yet and may belong here. `}
      <button type="button" className="linklike" onClick={onArrange}>
        Say when {undated === 1 ? 'it was' : 'they were'}
      </button>
    </p>
  )

  const worth = derived.length > 0 && (
    <section aria-label="Worth a look" className="here-section">
      <h3>
        <Hint says={WORTH_SAYS}>Worth a look</Hint>
      </h3>
      <p className="muted here-says">Noticed across your runes. Open one to see what it rests on.</p>
      <ul className="here-list">
        {derived.slice(0, WORTH_A_LOOK).map((item) => (
          <Row key={item.id} title={DERIVED_SAYS[item.kind]} onClick={() => onSelectDerived(item.kind, item.id)}>
            <span className="here-glyph">
              <Icon name={item.kind} size={18} />
            </span>
            <span className="here-name">
              <span className="here-kind">{DERIVED_NAMES[item.kind]}</span>
              {item.name}
            </span>
            {item.guess && <Guess />}
          </Row>
        ))}
      </ul>
      <p className="muted">
        {derived.length > WORTH_A_LOOK && `and ${derived.length - WORTH_A_LOOK} more. `}
        <Link to="/atlas/patterns">See them all</Link>
      </p>
    </section>
  )

  if (inside) {
    return (
      <div className="here">
        <header className="here-head">
          <h2 className="here-constellation">
            <Icon name="constellation" size={22} />
            {nameOf(inside)}
          </h2>
          <p className="muted">
            {count(inside.runes.length, 'rune', 'runes')}
            {inside.ownerName && ' · named by you'}
            {guessed(inside) && (
              <>
                {' '}
                · {inside.ownerName ? 'a theme found in your atlas' : 'a theme nobody has named'} <Guess />
              </>
            )}
          </p>
          <AskLjos kind="constellation" id={inside.id} name={nameOf(inside)} sure="a grouping" />
          {props.onNamed && <ConstellationWords key={inside.id} constellation={inside} onSaved={props.onNamed} />}
        </header>
        <ul className="here-list" aria-label="Runes here">
          {inside.runes.map((mark) => (
            <RuneRow key={mark.id} mark={mark} onSelect={onSelectNode} />
          ))}
        </ul>
        {worth}
      </div>
    )
  }

  if (area) {
    const held = new Set(here.flatMap((one) => one.runes.map((mark) => mark.id)))
    const alone = runes.filter((mark) => !held.has(mark.id)).sort((a, b) => b.evidence_count - a.evidence_count)
    return (
      <div className="here">
        <header className="here-head">
          <h2 style={{ color: areaCss(area.key) }}>{area.name}</h2>
          <p className="muted">
            {runes.length === 0
              ? chapter
                ? `Nothing here from ${CHAPTER_NAMES[chapter].toLowerCase()} yet.`
                : 'Nothing is known here yet.'
              : `${count(runes.length, 'rune', 'runes')} in ${count(here.length, 'constellation', 'constellations')}${when}`}
          </p>
        </header>
        {waiting}
        {here.length > 0 && (
          <ul className="here-list" aria-label="Constellations here">
            {here.map((one) => (
              <Row
                key={one.id}
                colour={areaCss(one.area)}
                onClick={() => onGo({ level: 'constellation', area: one.area, id: one.id })}
              >
                <span className="here-glyph">
                  <Icon name="constellation" size={20} />
                </span>
                <span className="here-name">
                  <span className="visually-hidden">Constellation: </span>
                  {nameOf(one)}
                </span>
                {guessed(one) && <Guess />}
                <span className="here-count" title={count(one.runes.length, 'rune', 'runes')}>
                  {one.runes.length}
                </span>
              </Row>
            ))}
          </ul>
        )}
        {alone.length > 0 && (
          <section aria-label="On their own" className="here-section">
            <h3>On their own</h3>
            <ul className="here-list">
              {alone.map((mark) => (
                <RuneRow key={mark.id} mark={mark} onSelect={onSelectNode} />
              ))}
            </ul>
          </section>
        )}
        {worth}
      </div>
    )
  }

  return (
    <div className="here">
      <header className="here-head">
        <h2>{chapter ? CHAPTER_NAMES[chapter] : 'Your Universe'}</h2>
        <p className="muted">
          {count(runes.length, 'rune', 'runes')} in {count(here.length, 'constellation', 'constellations')}
        </p>
      </header>
      {waiting}
      <ul className="here-list" aria-label="Parts of your life">
        {map.regions.map((region) => {
          const many = runes.filter((mark) => mark.life_area === region.key).length
          return (
            <Row
              key={region.key}
              colour={areaCss(region.key)}
              onClick={() => onGo({ level: 'area', area: region.key })}
            >
              <span className="here-dot" />
              <span className="here-name">{region.name}</span>
              <span className="here-count" title={count(many, 'rune', 'runes')}>
                {many}
              </span>
            </Row>
          )
        })}
      </ul>
      {worth}
      <details className="here-key">
        <summary>How to read your universe</summary>
        <Legend />
      </details>
    </div>
  )
}
