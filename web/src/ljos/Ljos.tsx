// Ljós, drawn once and used everywhere (plan v2 section 8.1). No tool draws its own.
// His picture is the owner's (D-129). His glow shows what he knows; it never measures the
// owner or their visits.
import type { CSSProperties } from 'react'

import picture from './ljos.png'

export type LjosState = 'listening' | 'curious' | 'playful' | 'quiet'

export const LJOS_STATES: Record<LjosState, string> = {
  listening: 'listening',
  curious: 'curious',
  playful: 'playful',
  quiet: 'quiet',
}

interface Props {
  state?: LjosState
  /** How much he knows, from 0 (dim) to 1 (bright). */
  glow?: number
  /** Width and height in pixels. */
  size?: number
  /** Hide him from assistive technology when a control beside him already names him. */
  decorative?: boolean
}

export default function Ljos({ state = 'listening', glow = 0.5, size = 160, decorative = false }: Props) {
  const light = Math.min(1, Math.max(0, glow))
  const name = decorative ? { 'aria-hidden': true } : { role: 'img', 'aria-label': `Ljós, ${LJOS_STATES[state]}` }
  return (
    <span className="ljos" data-state={state} style={{ width: size, height: size }} {...name}>
      <span
        className="ljos-glow"
        data-testid="ljos-glow"
        style={{ '--light': (0.25 + 0.75 * light).toFixed(2) } as CSSProperties}
      />
      <img className="ljos-figure" data-testid="ljos-figure" src={picture} alt="" width={size} height={size} draggable={false} />
    </span>
  )
}
