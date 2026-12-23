import { CHAPTER_NAMES, CHAPTERS } from './chapters'
import type { Chapter } from './types'

/** Which chapters something is in: any number of them. */
export default function ChapterChips({
  chosen,
  onChange,
  label,
  disabled = false,
}: {
  chosen: readonly Chapter[]
  onChange: (chapters: Chapter[]) => void
  label: string
  disabled?: boolean
}) {
  return (
    <div className="chapter-chips" role="group" aria-label={label}>
      {CHAPTERS.map((one) => {
        const on = chosen.includes(one)
        return (
          <button
            key={one}
            type="button"
            className="chip"
            aria-pressed={on}
            disabled={disabled}
            onClick={() => onChange(CHAPTERS.filter((other) => (other === one ? !on : chosen.includes(other))))}
          >
            {CHAPTER_NAMES[one]}
          </button>
        )
      })}
    </div>
  )
}
