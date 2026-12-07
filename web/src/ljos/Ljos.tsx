// Ljós, drawn once and used everywhere (plan v2 section 8.1). No tool draws its own.
// His glow shows what he knows; it never measures the owner or their visits.
import { useId } from 'react'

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

// A five-pointed star around (cx, cy).
function star(cx: number, cy: number, outer: number, inner: number): string {
  const points: string[] = []
  for (let i = 0; i < 10; i += 1) {
    const radius = i % 2 === 0 ? outer : inner
    const angle = (Math.PI / 5) * i - Math.PI / 2
    points.push(`${(cx + radius * Math.cos(angle)).toFixed(2)},${(cy + radius * Math.sin(angle)).toFixed(2)}`)
  }
  return points.join(' ')
}

export default function Ljos({ state = 'listening', glow = 0.5, size = 160, decorative = false }: Props) {
  const id = useId()
  const light = Math.min(1, Math.max(0, glow))
  const name = decorative ? {} : { role: 'img', 'aria-label': `Ljós, ${LJOS_STATES[state]}` }
  return (
    <svg
      className="ljos"
      data-state={state}
      viewBox="0 0 200 200"
      width={size}
      height={size}
      aria-hidden={decorative || undefined}
      focusable="false"
      {...name}
    >
      <defs>
        <radialGradient id={`${id}-glow`}>
          <stop offset="0" stopColor="var(--accent)" stopOpacity={0.12 + 0.4 * light} />
          <stop offset="1" stopColor="var(--accent)" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={`${id}-body`} cx="0.4" cy="0.32" r="0.8">
          <stop offset="0" stopColor="var(--card)" />
          <stop offset="1" stopColor="var(--panel)" />
        </radialGradient>
      </defs>
      <circle className="ljos-glow" data-testid="ljos-glow" cx="100" cy="108" r="96" fill={`url(#${id}-glow)`} />
      <g className="ljos-figure">
        <g className="ljos-ears" data-testid="ljos-ears" stroke="var(--accent-line)" strokeWidth="2">
          <circle cx="50" cy="52" r="30" fill={`url(#${id}-body)`} />
          <circle cx="150" cy="52" r="30" fill={`url(#${id}-body)`} />
          <circle cx="50" cy="52" r="16" fill="var(--accent-soft)" stroke="none" />
          <circle cx="150" cy="52" r="16" fill="var(--accent-soft)" stroke="none" />
        </g>
        <circle
          className="ljos-body"
          data-testid="ljos-body"
          cx="100"
          cy="112"
          r="62"
          fill={`url(#${id}-body)`}
          stroke="var(--accent-line)"
          strokeWidth="2"
        />
        <g className="ljos-eyes" fill="var(--text)">
          <ellipse cx="80" cy="96" rx="5" ry="6.5" />
          <ellipse cx="120" cy="96" rx="5" ry="6.5" />
        </g>
        <polygon
          className="ljos-star"
          data-testid="ljos-star"
          points={star(100, 136, 17, 7)}
          fill="var(--accent)"
          fillOpacity={0.35 + 0.65 * light}
        />
      </g>
    </svg>
  )
}
