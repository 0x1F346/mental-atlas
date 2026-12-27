import { useState } from 'react'

import { Icon } from '../icons'
import { addFlag, flagOn, removeFlag, useFlags, type FlagTarget } from './flags'

interface Props extends FlagTarget {
  /** What it is, for the button's name: "dread", "this line". */
  name?: string
}

/** One switch: flag a thing to bring to therapy, or take the flag off. */
export default function BringToTherapy({ kind, id, part, name }: Props) {
  const flags = useFlags()
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  const flag = flagOn(flags, { kind, id, part })

  async function toggle() {
    setBusy(true)
    setFailed(false)
    try {
      if (flag) await removeFlag(flag.id)
      else await addFlag({ kind, id, part })
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }

  const label = flag ? 'Flagged for therapy' : 'Flag for therapy'
  return (
    <span className="bring">
      <button
        type="button"
        className={flag ? 'bring-button flagged' : 'bring-button'}
        aria-pressed={Boolean(flag)}
        aria-label={name ? `${label}: ${name}` : label}
        disabled={busy || flags === null}
        onClick={toggle}
      >
        <Icon name="therapy" size={15} /> {label}
      </button>
      {failed && (
        <span role="alert" className="error">
          That did not save.
        </span>
      )}
    </span>
  )
}
