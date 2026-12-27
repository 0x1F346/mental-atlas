import { useId, useRef } from 'react'

import type { Conversation } from '../api/client'
import { Icon } from '../icons'
import { useMenu } from '../shell/NavMenu'

export type Stance = NonNullable<Conversation['stance']>
// How Ljós meets the owner in one conversation. He is a mirror unless they pick another.
const STANCES: { key: Stance; label: string; says: string }[] = [
  { key: 'mirror', label: 'Mirror', says: 'Reflects what you say and what your atlas holds.' },
  { key: 'coach', label: 'Coach', says: 'Helps you get clear on a next step that is yours to choose.' },
  { key: 'challenger', label: 'Challenger', says: 'Tests what you say against what your atlas holds.' },
]

/** Beside his name: how he meets the owner here. Resting on one says what it means (D-168). */
export default function StancePicker({ stance, onPick }: { stance: Stance; onPick: (stance: Stance) => void }) {
  const root = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useMenu(root)
  const id = useId()
  const now = STANCES.find((one) => one.key === stance)
  return (
    <div className="stance-picker" ref={root}>
      <button
        type="button"
        className="stance-button"
        aria-label={`How Ljós meets you: ${now?.label}`}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        {now?.label}
        <Icon name="chevron" size={14} />
      </button>
      {open && (
        <ul id={id} className="stance-list">
          {STANCES.map((one) => (
            <li key={one.key}>
              <button
                type="button"
                aria-pressed={one.key === stance}
                aria-describedby={`${id}-${one.key}`}
                onClick={() => {
                  setOpen(false)
                  if (one.key !== stance) onPick(one.key)
                }}
              >
                {one.label}
              </button>
              <span role="tooltip" id={`${id}-${one.key}`} className="stance-says">
                {one.says}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
