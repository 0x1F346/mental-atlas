import type { RelationshipType } from '../api/generated/vocabulary'
import type { Relationship } from './types'

/** How a relationship reads from its start, and from its end. */
export const RELATIONSHIP_PHRASES: Record<RelationshipType, [string, string]> = {
  LED_TO: ['Led to', 'Came after'],
  OCCURRED_IN: ['Showed up during', 'What showed up'],
  ABOUT: ['About', 'What is about this'],
  CAME_FROM: ['Came from', 'What came from this'],
  HOLDS: ['Holds', 'Held by'],
  HAS: ['Has', 'Belongs to'],
  BELONGS_TO: ['Belongs to', 'Members'],
  INVOLVES: ['Involves', 'Part of'],
  PART_OF: ['Part of', 'Includes'],
  SERVES: ['Serves the need', 'Served by'],
  HELPS: ['Helps', 'Helped by'],
  BLOCKS: ['Blocks', 'Blocked by'],
  CONFLICTS_WITH: ['Conflicts with', 'Conflicts with'],
  SEEN_IN: ['Seen in', 'Shows'],
  HAS_STEP: ['Has the step', 'A step of'],
  BETWEEN: ['Between', 'In a tension'],
  CONCERNS: ['Concerns', 'Concerned by'],
}

export function phrasesOf(type: string): [string, string] {
  return RELATIONSHIP_PHRASES[type as RelationshipType] ?? [type, type]
}

/** The connection kinds the map can show or hide, each covering related relationship types. */
export const CONNECTION_GROUPS = [
  { key: 'causes', label: 'Causes', types: ['LED_TO', 'CAME_FROM'] },
  { key: 'holds', label: 'Holds', types: ['HOLDS', 'HAS'] },
  { key: 'belonging', label: 'Belongs to', types: ['BELONGS_TO', 'PART_OF', 'INVOLVES', 'OCCURRED_IN'] },
  { key: 'needs', label: 'Serves and helps', types: ['SERVES', 'HELPS', 'BLOCKS'] },
  { key: 'conflicts', label: 'Conflicts', types: ['CONFLICTS_WITH', 'BETWEEN'] },
  { key: 'about', label: 'About', types: ['ABOUT', 'CONCERNS', 'SEEN_IN', 'HAS_STEP'] },
] as const satisfies readonly { key: string; label: string; types: readonly RelationshipType[] }[]

export type ConnectionGroup = (typeof CONNECTION_GROUPS)[number]['key']

/** Every relationship type covered by the given groups. */
export function typesIn(groups: ReadonlySet<ConnectionGroup>): Set<string> {
  const types = new Set<string>()
  for (const group of CONNECTION_GROUPS) {
    if (groups.has(group.key)) for (const type of group.types) types.add(type)
  }
  return types
}

/** Related items under the phrase that reads right from this side, in the order given. */
export function groupRelationships(relationships: Relationship[]): [string, Relationship[]][] {
  const groups = new Map<string, Relationship[]>()
  for (const relationship of relationships) {
    const phrases = phrasesOf(relationship.type)
    const heading = relationship.direction === 'out' ? phrases[0] : phrases[1]
    groups.set(heading, [...(groups.get(heading) ?? []), relationship])
  }
  return [...groups.entries()]
}
