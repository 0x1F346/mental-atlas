// Names for concept types and statuses, and how far a landmark has faded.
import type { NodeType, Status } from '../api/generated/vocabulary'
import type { Landmark } from './types'

export const TYPE_LABELS: Record<NodeType, string> = {
  person: 'Person',
  group: 'Group',
  situation: 'Situation',
  event: 'Event',
  feeling: 'Feeling',
  sensation: 'Sensation',
  belief: 'Belief',
  behaviour: 'Behaviour',
  need: 'Need',
  value: 'Value',
  goal: 'Goal',
  trait: 'Trait',
  role: 'Role',
  pattern: 'Pattern',
  tension: 'Tension',
  blind_spot: 'Blind spot',
  unsorted: 'Unsorted',
}

export const STATUS_LABELS: Record<Status, string> = {
  stated: 'Stated',
  observed: 'Observed',
  hypothesis: 'Hypothesis',
}

/** The six types with their own colour and their own filter chip; the rest sit under "More". */
export const MAIN_TYPES: NodeType[] = ['person', 'situation', 'event', 'feeling', 'belief', 'behaviour']

/**
 * Colours for concept types, where there is no sky to say which part of life a thing is
 * from: the network view and a transcript's chips. Other types share a neutral one (D-024).
 */
const TYPE_COLOURS: Partial<Record<NodeType, string>> = {
  person: '#FF9B85',
  situation: '#F2C36B',
  event: '#6FD6E8',
  feeling: '#B9A2FF',
  belief: '#5FE0C8',
  behaviour: '#F08FC0',
}
const OTHER_TYPE_COLOUR = '#B9B3D1'

export function typeColour(type: NodeType): string {
  return TYPE_COLOURS[type] ?? OTHER_TYPE_COLOUR
}

export const NOTICED_LABELS = { self: 'Me', therapist: 'My therapist', ai: 'Inferred' } as const

export function landmarkLabel(mark: Pick<Landmark, 'type' | 'name' | 'status'>): string {
  return `${TYPE_LABELS[mark.type]}: ${mark.name} (${STATUS_LABELS[mark.status].toLowerCase()})`
}

/** What a reader hears for a theme or a pattern: its kind, its name and its label. */
export function derivedLabel(kind: string, item: { name: string; status: Status }): string {
  return `${kind}: ${item.name} (${STATUS_LABELS[item.status].toLowerCase()})`
}

const FADE_DAYS = 120
const DAY_MS = 86_400_000

/**
 * How far a landmark has faded, 0 (just mentioned) to 1 (unmentioned for four months or
 * more), counted back from the newest mention on the map rather than from today.
 */
export function fadeOf(lastSeenAt: string | null, newest: number): number {
  if (!lastSeenAt) return 1
  return Math.min(1, Math.max(0, (newest - Date.parse(lastSeenAt)) / DAY_MS / FADE_DAYS))
}

export function newestMention(landmarks: Landmark[]): number {
  return Math.max(0, ...landmarks.map((mark) => (mark.last_seen_at ? Date.parse(mark.last_seen_at) : 0)))
}
