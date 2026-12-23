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
  minus: <path d="M5 12h14" />,
  fit: <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />,
  filter: <path d="M4 6h16M7 12h10M10 18h4" />,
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
