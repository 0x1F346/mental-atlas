// Line icons, 24×24, drawn with currentColor. A concept type is its rune: the same carved
// mark it has in the sky (web/src/cosmos/glyphs.ts, D-120).
import type { ReactNode } from 'react'

import type { NodeType } from './api/generated/vocabulary'
import { GLYPHS } from './cosmos/glyphs'

const PATHS = {
  close: <path d="M6 6l12 12M18 6L6 18" />,
  play: <path d="M8 5.5v13l11-6.5z" fill="currentColor" />,
  pause: <path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z" fill="currentColor" />,
  arrow: <path d="M5 12h14M13 6l6 6-6 6" />,
  supports: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  contradicts: <path d="M5 9h14M5 15h14M15 5L9 19" />,
  waveform: <path d="M4 10v4M8 6v12M12 9v6M16 4v16M20 10v4" />,
  talk: <path d="M4 5.5h16v10.5H10l-4.5 3.5V16H4z" />,
  mic: (
    <>
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" />
    </>
  ),
  page: <path d="M7 3h8l4 4v14H7zM15 3v4h4M10 12h6M10 16h6" />,
  upload: <path d="M12 16V5M7 10l5-5 5 5M5 20h14" />,
  lock: (
    <>
      <rect x="5" y="11" width="14" height="9" rx="2" />
      <path d="M8 11V8a4 4 0 0 1 8 0v3" />
    </>
  ),
  plus: <path d="M12 5v14M5 12h14" />,
  /** A guess: nobody has said it directly. */
  guess: <path d="M12 4.5v15M5.5 8.25l13 7.5M18.5 8.25l-13 7.5" />,
  minus: <path d="M5 12h14" />,
  fit: <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />,
  filter: <path d="M4 6h16M7 12h10M10 18h4" />,
  search: (
    <>
      <circle cx="10.5" cy="10.5" r="6" />
      <path d="M15 15l5 5" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5V12l3 2" />
    </>
  ),
  sound: <path d="M4 14v-4M8 17V7M12 20V4M16 16V8M20 14v-4" />,
  note: (
    <>
      <path d="M9 17.5V5.5l10-2v12" />
      <circle cx="6.5" cy="17.5" r="2.5" />
      <circle cx="16.5" cy="15.5" r="2.5" />
    </>
  ),
  chevron: <path d="M6 9.5l6 6 6-6" />,
  back: <path d="M19 12H5M11 6l-6 6 6 6" />,
  expand: <path d="M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7" />,
  help: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M9.6 9.6a2.5 2.5 0 1 1 3.6 2.2c-.8.4-1.2.9-1.2 1.8M12 16.6v.1" />
    </>
  ),
  settings: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M5.6 18.4l1.8-1.8M16.6 7.4l1.8-1.8" />
    </>
  ),
  // A few stars joined into a figure: a constellation, as the sky draws one.
  constellation: (
    <>
      <path d="M5 16.5l4.5-8 5.5 3 4-6M15 11.5l2 7" opacity="0.7" />
      <circle cx="5" cy="16.5" r="1.6" fill="currentColor" stroke="none" />
      <circle cx="9.5" cy="8.5" r="1.9" fill="currentColor" stroke="none" />
      <circle cx="15" cy="11.5" r="1.6" fill="currentColor" stroke="none" />
      <circle cx="19" cy="5.5" r="1.4" fill="currentColor" stroke="none" />
      <circle cx="17" cy="18.5" r="1.4" fill="currentColor" stroke="none" />
    </>
  ),
  // A pen: the owner's own words.
  edit: <path d="M4 20l1-4.5L15.5 5l3.5 3.5L8.5 19zM13.5 7l3.5 3.5" />,
  // The tabs of a phone, and the places behind them.
  today: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2M6 6l1.4 1.4M16.6 16.6L18 18M6 18l1.4-1.4M16.6 7.4L18 6" />
    </>
  ),
  more: (
    <>
      <circle cx="5.5" cy="12" r="1.5" fill="currentColor" stroke="none" />
      <circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none" />
      <circle cx="18.5" cy="12" r="1.5" fill="currentColor" stroke="none" />
    </>
  ),
  // Something to hold on to.
  plan: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <circle cx="12" cy="12" r="3.5" />
      <path d="M6 6l3.5 3.5M14.5 14.5L18 18M18 6l-3.5 3.5M9.5 14.5L6 18" />
    </>
  ),
  routes: (
    <>
      <path d="M7 6.5h7a3.5 3.5 0 0 1 0 7h-4a3.5 3.5 0 0 0 0 7h7" transform="translate(0 -1.5)" />
      <circle cx="5" cy="5" r="1.6" />
      <circle cx="19" cy="19" r="1.6" />
    </>
  ),
  breath: <path d="M3.5 9.5h9.5a2.75 2.75 0 1 0-2.6-3.6M3.5 13.5h14a2.75 2.75 0 1 1-2.6 3.6M3.5 17.5h7" />,
  moon: <path d="M19.5 14.2A8 8 0 1 1 9.8 4.5a6.4 6.4 0 0 0 9.7 9.7z" />,
  flask: <path d="M9 3.5h6M10 3.5v6L5.2 18a1.7 1.7 0 0 0 1.5 2.5h10.6a1.7 1.7 0 0 0 1.5-2.5L14 9.5v-6M7.8 14.5h8.4" />,
  book: <path d="M12 6.5C10 5 7.5 4.5 4 4.5v13c3.5 0 6 .5 8 2 2-1.5 4.5-2 8-2v-13c-3.5 0-6 .5-8 2zM12 6.5v13" />,
  // The five ways to add to the atlas.
  checkin: <path d="M12 20s-7-4.4-7-9.6A4 4 0 0 1 12 8a4 4 0 0 1 7 2.4C19 15.6 12 20 12 20z" />,
  journal: <path d="M6 4h11a1 1 0 0 1 1 1v15H7a1.5 1.5 0 0 1 0-3h11M9.5 8.5h5M9.5 12h5" />,
  therapy: (
    <>
      <path d="M4 6.5h10v7H9l-3 2.5v-2.5H4z" />
      <path d="M17 10h3v6.5h-1.5V19L16 16.5h-4" />
    </>
  ),
  signals: <path d="M3 12.5h4l2.2-6 3.6 11 2.4-7 1.3 2H21" />,
  sources: <path d="M12 4l8 4-8 4-8-4zM4 12l8 4 8-4M4 16l8 4 8-4" />,
} satisfies Record<string, ReactNode>

export type IconName = keyof typeof PATHS | NodeType

function isRune(name: IconName): name is NodeType {
  return name in GLYPHS
}

export function Icon({ name, size = 16, className }: { name: IconName; size?: number; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
      style={{ flex: 'none' }}
    >
      {isRune(name) ? (
        <path d={GLYPHS[name]} transform="translate(12 12)" fill="currentColor" stroke="none" />
      ) : (
        PATHS[name]
      )}
    </svg>
  )
}

/** Every concept type has its own rune (D-024, D-120). */
export function typeIcon(type: NodeType): IconName {
  return type
}
