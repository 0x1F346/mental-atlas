import GuessBadge from './GuessBadge'

/**
 * How sure an item is, as one small sign to the left of its name (D-167): the ring that
 * its rune wears in the sky, or the sign of a hypothesis. Resting on it says it in words.
 */
export default function StandingMark({ status, line, hypothesis }: { status: string; line: string; hypothesis: boolean }) {
  return (
    <span
      className={`hint standing-mark${hypothesis ? ' hypothesis' : ''}`}
      tabIndex={0}
      role="note"
      aria-label={line}
      data-testid="status-line"
    >
      {hypothesis ? <GuessBadge says="" /> : <span className={`status-mark status-${status}`} aria-hidden="true" />}
      <span className="hint-tip" aria-hidden="true">
        {line}
      </span>
    </span>
  )
}
