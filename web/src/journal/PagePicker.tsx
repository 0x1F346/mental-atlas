import { useRef, useState } from 'react'

import { sendPage } from './page'

/**
 * Photograph a handwritten page, or choose a picture of one (plan v2 section 9.3). On a
 * phone the browser offers the camera. The page is read, and the owner checks the text
 * before anything is sent to the atlas.
 */
export default function PagePicker({ onSent }: { onSent: (entryId: string) => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function chosen(file: File | undefined) {
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      onSent(await sendPage(file))
    } catch {
      setError('The page could not be sent. Use a JPEG or PNG picture and try again.')
      setBusy(false)
    }
  }

  return (
    <div className="journal-picker">
      <button type="button" onClick={() => input.current?.click()} disabled={busy}>
        {busy ? 'Sending…' : 'Photograph a page'}
      </button>
      <input
        ref={input}
        type="file"
        accept="image/*"
        className="visually-hidden"
        aria-label="A picture of a page"
        tabIndex={-1}
        onChange={(event) => {
          const file = event.target.files?.[0]
          // Cleared, so the same picture can be chosen again after a failure.
          event.target.value = ''
          void chosen(file)
        }}
      />
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </div>
  )
}
