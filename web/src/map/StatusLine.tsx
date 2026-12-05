/** The plain-language status of an item. A hypothesis always shows its label. */
export default function StatusLine({ status, line, hypothesis }: { status: string; line: string; hypothesis: boolean }) {
  const cut = line.indexOf(':')
  return (
    <p className={`status-line${hypothesis ? ' hypothesis' : ''}`} data-testid="status-line">
      <span className={`status-mark status-${status}`} aria-hidden="true" />
      <span>
        {cut > 0 ? (
          <>
            <strong>{line.slice(0, cut + 1)}</strong>
            {line.slice(cut + 1)}
          </>
        ) : (
          line
        )}
      </span>
    </p>
  )
}
