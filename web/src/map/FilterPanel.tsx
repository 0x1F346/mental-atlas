import type { ReactNode } from 'react'

import type { Source } from '../api/client'
import { NODE_TYPES, type NodeType } from '../api/generated/vocabulary'
import { Icon, typeIcon } from '../icons'
import Hint from '../shell/Hint'
import { NOTICED_LABELS, TYPE_LABELS } from './appearance'
import { type Filters, isFiltering, NOTICED, noFilters, toggle } from './filters'
import { GOAL_CATEGORIES, labelValue, TIME_STATUSES } from './labels'
import type { Framework, Lens } from './lens'
import { CONNECTION_GROUPS, type ConnectionGroup } from './relationships'
import type { MapDocument } from './types'

/** What the analysis found, each kind of which can be put away. */
export interface Inferred {
  themes: boolean
  patterns: boolean
  markers: boolean
}

interface Props {
  map: MapDocument
  sources: Source[]
  filters: Filters
  onFilters: (filters: Filters) => void
  hiddenGroups: Set<ConnectionGroup>
  onHiddenGroups: (groups: Set<ConnectionGroup>) => void
  inferred: Inferred
  onInferred: (inferred: Inferred) => void
  frameworks: Framework[]
  lens: Lens | null
  lensKey: string | null
  onLens: (key: string | null) => void
  /** How many concepts are shown, and out of how many. */
  shown: number
  total: number
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" className="chip" aria-pressed={on} onClick={onClick}>
      {children}
    </button>
  )
}

/** What each row of filters is, said when its name is pointed at. */
const SAYS = {
  type: 'What kind of thing a rune is: a person, a feeling, a belief, a need and so on. Choose some to see only those.',
  connections: 'The lines between runes, by what they mean. Switch one off to hide those lines.',
  inferred:
    'Worked out from your atlas rather than said by anyone: themes, patterns, tensions and blind spots. They are guesses for you to judge.',
  lens: 'Shows what a school of therapy calls each type, beside its plain name. It changes the words only, never your atlas.',
  now: 'Your atlas shows what is part of your life now. What is past, or that you have worked through, is still there, drawn faintly. "Everything" draws it all alike.',
  time: 'Whether something is part of your life now, in the past, worked through, or not settled yet. Choose some to see only those.',
  goals: 'Your goals, by the part of life each belongs to.',
  noticed: 'Who it came from: your own words, your therapist\'s, or a reading worked out from them.',
  source: 'Show only what came from one recording, journal entry or conversation.',
}

/** What the sky shows and what it leaves out. Folded away until it is wanted. */
export default function FilterPanel(props: Props) {
  const { map, sources, filters, onFilters, hiddenGroups, onHiddenGroups, inferred, onInferred, frameworks, lens } = props
  const typesPresent = NODE_TYPES.filter((type) => map.landmarks.some((mark) => mark.type === type))
  // A filter row appears only once some concept carries that label.
  const someOver = map.landmarks.some((mark) => mark.over)
  const timesPresent = TIME_STATUSES.filter((value) => map.landmarks.some((mark) => mark.labels?.time_status === value))
  const categoriesPresent = GOAL_CATEGORIES.filter((value) =>
    map.landmarks.some((mark) => mark.labels?.category === value),
  )
  const themeCount = map.territories.length
  const patternCount = map.routes.length
  const markerCount = map.markers.length
  const typeChip = (type: NodeType) => (
    <Chip
      key={type}
      on={filters.types.has(type)}
      onClick={() => onFilters({ ...filters, types: toggle(filters.types, type) })}
    >
      <Icon name={typeIcon(type)} size={15} />
      {TYPE_LABELS[type]}
      {lens?.terms[type] && <span className="lens-term"> · {lens.terms[type]}</span>}
    </Chip>
  )

  return (
    <section id="map-filters" className="map-filters" aria-label="Filters">
      <div className="filter-row" role="group" aria-label="Filter by type">
        <span className="filter-label">
          <Hint says={SAYS.type}>Type</Hint>
        </span>
        {typesPresent.map(typeChip)}
      </div>
      <div className="filter-row" role="group" aria-label="Connections shown">
        <span className="filter-label">
          <Hint says={SAYS.connections}>Connections</Hint>
        </span>
        {CONNECTION_GROUPS.map((group) => (
          <Chip
            key={group.key}
            on={!hiddenGroups.has(group.key)}
            onClick={() => onHiddenGroups(toggle(hiddenGroups, group.key))}
          >
            {group.label}
          </Chip>
        ))}
      </div>
      {themeCount + patternCount + markerCount > 0 && (
        <div className="filter-row" role="group" aria-label="Inferred">
          <span className="filter-label">
          <Hint says={SAYS.inferred}>Inferred</Hint>
        </span>
          {themeCount > 0 && (
            <Chip on={inferred.themes} onClick={() => onInferred({ ...inferred, themes: !inferred.themes })}>
              Themes · {themeCount}
            </Chip>
          )}
          {patternCount > 0 && (
            <Chip on={inferred.patterns} onClick={() => onInferred({ ...inferred, patterns: !inferred.patterns })}>
              Patterns · {patternCount}
            </Chip>
          )}
          {markerCount > 0 && (
            <Chip on={inferred.markers} onClick={() => onInferred({ ...inferred, markers: !inferred.markers })}>
              Tensions and blind spots · {markerCount}
            </Chip>
          )}
        </div>
      )}
      {frameworks.length > 0 && (
        <div className="filter-row" role="group" aria-label="Framework terms">
          <span className="filter-label">
          <Hint says={SAYS.lens}>Lens</Hint>
        </span>
          {frameworks.map((framework) => (
            <Chip
              key={framework.key}
              on={props.lensKey === framework.key}
              onClick={() => props.onLens(props.lensKey === framework.key ? null : framework.key)}
            >
              {framework.name}
            </Chip>
          ))}
          {lens && (
            <p className="filter-note" role="status">
              Showing {lens.name}’s word beside each type.
            </p>
          )}
        </div>
      )}
      {someOver && (
        <div className="filter-row" role="group" aria-label="What is drawn brightly">
          <span className="filter-label">
            <Hint says={SAYS.now}>Bright</Hint>
          </span>
          {([false, true] as const).map((everything) => (
            <Chip
              key={String(everything)}
              on={filters.everything === everything}
              onClick={() => onFilters({ ...filters, everything })}
            >
              {everything ? 'Everything' : 'What is now'}
            </Chip>
          ))}
        </div>
      )}
      {timesPresent.length > 0 && (
        <div className="filter-row" role="group" aria-label="Filter by time">
          <span className="filter-label">
          <Hint says={SAYS.time}>Time</Hint>
        </span>
          {timesPresent.map((value) => (
            <Chip
              key={value}
              on={filters.times.has(value)}
              onClick={() => onFilters({ ...filters, times: toggle(filters.times, value) })}
            >
              {labelValue(value)}
            </Chip>
          ))}
        </div>
      )}
      {categoriesPresent.length > 0 && (
        <div className="filter-row" role="group" aria-label="Filter goals by part of life">
          <span className="filter-label">
          <Hint says={SAYS.goals}>Goals</Hint>
        </span>
          {categoriesPresent.map((value) => (
            <Chip
              key={value}
              on={filters.categories.has(value)}
              onClick={() => onFilters({ ...filters, categories: toggle(filters.categories, value) })}
            >
              {labelValue(value)}
            </Chip>
          ))}
        </div>
      )}
      <div className="filter-row" role="group" aria-label="Filter by who noticed it">
        <span className="filter-label">
          <Hint says={SAYS.noticed}>Noticed by</Hint>
        </span>
        <Chip on={filters.noticed.size === 0} onClick={() => onFilters({ ...filters, noticed: new Set() })}>
          Anyone
        </Chip>
        {NOTICED.map((who) => (
          <Chip
            key={who}
            on={filters.noticed.has(who)}
            onClick={() => onFilters({ ...filters, noticed: toggle(filters.noticed, who) })}
          >
            {NOTICED_LABELS[who]}
          </Chip>
        ))}
      </div>
      <div className="filter-row filter-source">
        <span className="filter-label">
          <Hint says={SAYS.source}>Source</Hint>
        </span>
        <select aria-label="Source" value={filters.sourceId} onChange={(e) => onFilters({ ...filters, sourceId: e.target.value })}>
          <option value="">All sources</option>
          {sources.map((source) => (
            <option key={source.id} value={source.id}>
              {source.title}
            </option>
          ))}
        </select>
      </div>
      <p className="filter-foot">
        <span className="map-count" data-testid="map-count">
          {props.shown} of {props.total} concepts
        </span>
        {isFiltering(filters) && (
          <button type="button" className="linklike" onClick={() => onFilters({ ...noFilters(), everything: filters.everything })}>
            Clear the filters
          </button>
        )}
      </p>
    </section>
  )
}
