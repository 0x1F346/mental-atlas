import { Icon } from '../icons'

/** The small round sign of a hypothesis: nobody has said this directly. Its words are read out, and shown on resting. */
export default function GuessBadge({ says = 'Hypothesis: nobody has said this directly.' }: { says?: string }) {
  return (
    <span className="guess-badge" title={says}>
      <Icon name="guess" size={12} />
      <span className="visually-hidden">Hypothesis</span>
    </span>
  )
}
