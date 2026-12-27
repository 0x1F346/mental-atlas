import type { RelationshipType } from '../api/generated/vocabulary'
import type { NodeDetail, Relationship } from './types'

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

/** The verb of a connection said as a sentence: for a rune, and for the owner ("You hold..."). */
const VERBS: Record<RelationshipType, [string, string]> = {
  LED_TO: ['led to', 'led to'],
  OCCURRED_IN: ['showed up during', 'showed up during'],
  ABOUT: ['is about', 'are about'],
  CAME_FROM: ['came from', 'came from'],
  HOLDS: ['holds', 'hold'],
  HAS: ['has', 'have'],
  BELONGS_TO: ['belongs to', 'belong to'],
  INVOLVES: ['involves', 'involve'],
  PART_OF: ['is part of', 'are part of'],
  SERVES: ['serves the need', 'serve the need'],
  HELPS: ['helps', 'help'],
  BLOCKS: ['gets in the way of', 'get in the way of'],
  CONFLICTS_WITH: ['conflicts with', 'conflict with'],
  SEEN_IN: ['was seen in', 'were seen in'],
  HAS_STEP: ['has the step', 'have the step'],
  BETWEEN: ['is between', 'are between'],
  CONCERNS: ['concerns', 'concern'],
}
/** What the owner's own rune is called when the atlas is made, and once they have said their name. */
let ownerNames = new Set(['Me'])

export function setOwnerName(name: string | null) {
  ownerNames = new Set(name ? ['Me', name] : ['Me'])
}

/** A connection as a sentence: “dread” led to “going quiet”; You hold “I am too much”. */
export function sentenceOf(from: string, type: RelationshipType, to: string): string {
  const mine = ownerNames.has(from)
  return `${mine ? 'You' : `“${from}”`} ${VERBS[type][mine ? 1 : 0]} ${ownerNames.has(to) ? 'you' : `“${to}”`}`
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

/** Who a heading speaks of: the owner, somebody else, or a thing. */
type Whom = 'you' | 'they' | 'it'

function whomOf(node: Pick<NodeDetail, 'type' | 'is_self'>): Whom {
  if (node.is_self) return 'you'
  return node.type === 'person' || node.type === 'group' ? 'they' : 'it'
}

const OBJECT: Record<Whom, string> = { you: 'you', they: 'them', it: 'it' }
/** "you help", "they help", "it helps". */
const verb = (whom: Whom, plain: string, it: string) => `${whom} ${whom === 'it' ? it : plain}`

/**
 * The headings of the list of related runes, from the side of the rune whose card it is
 * (D-167). They are questions a person would ask of it, not the names of the connections.
 */
const HEADINGS: Record<RelationshipType, [(whom: Whom) => string, (whom: Whom) => string]> = {
  LED_TO: [(w) => `What ${w} led to`, (w) => `What led to ${OBJECT[w]}`],
  OCCURRED_IN: [() => 'When it showed up', () => 'What came up in the moment'],
  ABOUT: [
    () => 'Who or what it is about',
    (w) => `Thoughts and feelings about ${w === 'you' ? 'yourself' : OBJECT[w]}`,
  ],
  CAME_FROM: [() => 'Where it comes from', (w) => (w === 'it' ? 'What grew out of it' : `What began with ${OBJECT[w]}`)],
  HOLDS: [(w) => `What ${verb(w, 'believe and care about', 'holds')}`, () => 'Whose it is'],
  HAS: [(w) => `What ${verb(w, 'are like, and need', 'is like, and needs')}`, () => 'Whose it is'],
  BELONGS_TO: [(w) => `Where ${verb(w, 'belong', 'belongs')}`, () => 'Who belongs here'],
  INVOLVES: [() => 'Who was part of it', (w) => `Moments and situations with ${OBJECT[w]}`],
  PART_OF: [() => 'The bigger picture', () => 'What happened within it'],
  SERVES: [() => 'The need underneath', () => 'What tries to meet this need'],
  HELPS: [(w) => `What ${verb(w, 'help with', 'helps with')}`, () => 'What helps'],
  BLOCKS: [(w) => `What ${verb(w, 'get in the way of', 'gets in the way of')}`, () => 'What gets in the way'],
  CONFLICTS_WITH: [() => 'What pulls against it', () => 'What pulls against it'],
  SEEN_IN: [() => 'Where it was seen', () => 'What can be seen in it'],
  HAS_STEP: [() => 'How it goes', () => 'A pattern it belongs to'],
  BETWEEN: [() => 'What it pulls between', () => 'Where it is pulled two ways'],
  CONCERNS: [() => 'What it is about', () => 'What may be easy to miss'],
}

/** Related items under a heading that reads right from this side, in the order given. */
export function groupRelated(
  relationships: Relationship[],
  node: Pick<NodeDetail, 'type' | 'is_self'>,
): [string, Relationship[]][] {
  const whom = whomOf(node)
  const groups = new Map<string, Relationship[]>()
  for (const relationship of relationships) {
    const [out, into] = HEADINGS[relationship.type]
    const heading = (relationship.direction === 'out' ? out : into)(whom)
    groups.set(heading, [...(groups.get(heading) ?? []), relationship])
  }
  return [...groups.entries()]
}
