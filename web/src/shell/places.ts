// Where everything is, in the order it is offered: in the top bar of a wide screen, and
// behind the tabs of a phone.
import type { IconName } from '../icons'

export interface Place {
  to: string
  label: string
  icon: IconName
  /** A few words on what is there, shown under the name. */
  says?: string
}

export const UNDERSTAND: Place[] = [
  { to: '/atlas/timeline', icon: 'signals', label: 'Timeline', says: 'Mood, body signals and events, side by side' },
  { to: '/reviews', icon: 'clock', label: 'Looking back', says: 'A week or a month: what came up, what changed' },
  { to: '/atlas/patterns', icon: 'routes', label: 'Patterns', says: 'What repeats, pulls apart, or goes unseen' },
  { to: '/atlas/network', icon: 'constellation', label: 'Network', says: 'The same runes, drawn by their connections' },
]

export const ACT: Place[] = [
  { to: '/practices', icon: 'breath', label: 'Practices', says: 'Breathing, grounding, and ones of your own' },
  { to: '/journeys', icon: 'moon', label: 'Journeys', says: 'Prepare, sit, and take in the days after' },
  { to: '/experiments', icon: 'flask', label: 'Experiments', says: 'Try something for a while and watch a measure' },
  { to: '/library', icon: 'book', label: 'Library', says: 'Books, talks and passages you kept' },
]

/** The owner's own corner: everything about the app itself. */
export const YOURS: Place[] = [
  { to: '/profile', icon: 'person', label: 'Profile' },
  { to: '/settings', icon: 'settings', label: 'Settings' },
  { to: '/language', icon: 'talk', label: 'Language' },
  { to: '/how', icon: 'help', label: 'About' },
]

/** Whether the page that is open is one of these, or under one of them. */
export const isAt = (pathname: string, places: readonly { to: string }[]) =>
  places.some(({ to }) => pathname === to || pathname.startsWith(`${to}/`))
