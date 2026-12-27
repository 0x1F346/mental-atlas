/**
 * The first words, in the middle of a universe that has nothing in it yet (D-180). They
 * stand where the owner's own star will be, and are gone once there is a rune.
 */
interface Props {
  /** Everything has just been deleted, and the stars have gone out. */
  emptied: boolean
  onTalk?: () => void
  onAdd?: () => void
}

export default function Welcome({ emptied, onTalk, onAdd }: Props) {
  return (
    <>
      <svg className="welcome-star" viewBox="-20 -20 40 40" aria-hidden="true">
        <path d="M0-19 2.2-2.2 19 0 2.2 2.2 0 19-2.2 2.2-19 0-2.2-2.2Z" />
      </svg>
      {emptied && (
        <p className="welcome-gone" role="status">
          Everything is deleted.
        </p>
      )}
      <h2>Your universe begins here</h2>
      <p>Every star in it will be something you have said, felt or lived, in your own words.</p>
      <div className="welcome-ways">
        <button type="button" onClick={onTalk}>
          Say hello to Ljós
        </button>
        <button type="button" className="quiet" onClick={onAdd}>
          Add something yourself
        </button>
      </div>
    </>
  )
}
