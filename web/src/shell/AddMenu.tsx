import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { Icon, type IconName } from '../icons'
import Ljos from '../ljos/Ljos'
import { FROM_ADD } from './trail'

interface Way {
  to: string
  icon: IconName
  name: string
  /** A few words, always under the name. */
  short: string
  /** What Ljós says about it while the pointer rests on it. */
  says: string
}

/** Every way something reaches the atlas (D-130). Medication is away for now. */
export const WAYS: Way[] = [
  {
    to: '/check-in',
    icon: 'checkin',
    name: 'Check-in',
    short: 'How you are today',
    says: 'A minute to say how you are: mood, energy, sleep, and a few words if you like.',
  },
  {
    to: '/journal',
    icon: 'journal',
    name: 'Journal',
    short: 'Your own words',
    says: 'Write, speak, or add a photo or file. I read it and put what I find on your atlas.',
  },
  {
    to: '/record',
    icon: 'mic',
    name: 'Record',
    short: 'A session, or a thought',
    says: 'Record a therapy session, a voice journal, or anything you want to say out loud.',
  },
  {
    to: '/therapy',
    icon: 'therapy',
    name: 'Therapy',
    short: 'Sessions and homework',
    says: 'Your appointments, what you want to bring up, your homework, and a brief before each session.',
  },
  {
    to: '/signals',
    icon: 'signals',
    name: 'Body signals',
    short: 'Sleep, steps, heart rate',
    says: 'Sleep, steps and heart rate: typed in, or brought over from Apple Health.',
  },
  {
    to: '/sources',
    icon: 'sources',
    name: 'Sources',
    short: 'Recordings and transcripts',
    says: 'Add a recording or a transcript, such as a therapy session, and see everything your atlas is drawn from.',
  },
]

const ASKS = 'What would you like to add?'

/**
 * The one way in for everything that feeds the atlas: a sheet over it, with the sky dimmed
 * behind. Ljós asks, and says what each choice is while it is pointed at.
 */
export default function AddMenu({ onClose }: { onClose: () => void }) {
  const [says, setSays] = useState<string | null>(null)
  const sheet = useRef<HTMLElement>(null)

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    // The sheet itself takes the keyboard, so Ljós's question is read before any answer to it.
    sheet.current?.focus()
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.stopPropagation()
        onClose()
        return
      }
      if (event.key !== 'Tab' || !sheet.current) return
      // Tab stays in the sheet while it is open.
      const stops = [...sheet.current.querySelectorAll<HTMLElement>('a, button')]
      const first = stops[0]
      const last = stops.at(-1)
      if (!first || !last) return
      if (event.shiftKey && (document.activeElement === first || document.activeElement === sheet.current)) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', onKey, true)
    return () => {
      document.removeEventListener('keydown', onKey, true)
      before?.focus?.()
    }
  }, [onClose])

  return (
    <div
      className="add-veil"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <section
        ref={sheet}
        className="add-sheet"
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-title"
        tabIndex={-1}
      >
        <h2 id="add-title" className="visually-hidden">
          Add to your atlas
        </h2>
        <div className="add-ljos">
          <Ljos size={104} decorative />
          <p className="add-says" aria-live="polite">
            {says ?? ASKS}
          </p>
        </div>
        <ul className="add-ways">
          {WAYS.map((way) => (
            <li key={way.to}>
              <Link
                to={way.to}
                state={FROM_ADD}
                className="add-way"
                onClick={onClose}
                onMouseEnter={() => setSays(way.says)}
                onMouseLeave={() => setSays(null)}
                onFocus={() => setSays(way.says)}
                onBlur={() => setSays(null)}
              >
                <span className="add-way-icon">
                  <Icon name={way.icon} size={26} />
                </span>
                <span className="add-way-name">{way.name}</span>
                <span className="add-way-short">{way.short}</span>
              </Link>
            </li>
          ))}
        </ul>
        <button type="button" className="icon-button add-close" aria-label="Close" onClick={onClose}>
          <Icon name="close" size={18} />
        </button>
      </section>
    </div>
  )
}
