import { createContext, useContext, useState } from 'react'

import { useSaving } from '../signals/useSaving'

export type SaveNote = (key: string, text: string) => Promise<void>
/** How a note is saved, for every finding on the page. Without one, notes are not offered. */
export const NoteContext = createContext<SaveNote | null>(null)

/** As the API takes it. */
export const MAX_NOTE = 1000

/** The form of a note on one finding (D-179). It is about the finding, and decides nothing. */
export function NoteForm({ itemKey, label, note, close }: { itemKey: string; label: string; note: string | null; close: () => void }) {
  const saveNote = useContext(NoteContext)
  const [text, setText] = useState(note ?? '')
  const { busy, error, run } = useSaving()
  async function save(words: string) {
    if (await run(async () => saveNote?.(itemKey, words))) close()
  }
  return (
    <form
      className="review-editor stack"
      aria-label={`Note on ${label}`}
      onSubmit={(event) => {
        event.preventDefault()
        void save(text)
      }}
    >
      <label>
        What is right or wrong about this?
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          rows={2}
          maxLength={MAX_NOTE}
          placeholder="Too strong. Or: this is my mother, not my sister."
          autoFocus
        />
      </label>
      <p className="muted">For making the pipeline better. It changes nothing in your atlas, and Ljós never sees it.</p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <div className="row">
        <button type="submit" className="small" disabled={busy}>
          Save note
        </button>
        {note && (
          <button type="button" className="quiet small" disabled={busy} onClick={() => save('')}>
            Remove note
          </button>
        )}
        <button type="button" className="quiet small" onClick={close}>
          Cancel
        </button>
      </div>
    </form>
  )
}
