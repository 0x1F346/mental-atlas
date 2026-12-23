import type { CSSProperties } from 'react'

import { Icon } from '../icons'
import { CHAPTER_NAMES, CHAPTERS, countsOf, withoutTime, yearsOf } from './chapters'
import type { Chapter, MapDocument } from './types'

interface Props {
  map: MapDocument
  /** The chapter that is open; null for the whole life. */
  chapter: Chapter | null
  onSlide: (to: Chapter | null) => void
  /** Whether the card that says when things were is open. */
  arranging: boolean
  onArrange: () => void
}

const MIDDLE = 1

/**
 * The slider over the sky. It is a real range input under a drawn one, so that it can be
 * dragged, pressed anywhere along its length, or moved with the arrow keys. With the whole
 * life in view its light lies over all of it; on a chapter it draws in to that one.
 */
export default function ChapterSlider({ map, chapter, onSlide, arranging, onArrange }: Props) {
  const counts = countsOf(map)
  const undated = withoutTime(map).length
  const at = chapter ? CHAPTERS.indexOf(chapter) : MIDDLE
  const slide = (value: string) => onSlide(CHAPTERS[Number(value)] ?? null)
  return (
    <section className="chapters glass" data-clear="top" aria-label="Chapters of your life">
      <button type="button" className="chapters-all" aria-pressed={chapter === null} onClick={() => onSlide(null)}>
        Whole life
      </button>
      <div className="chapters-rail" data-chapter={chapter ?? 'all'} style={{ '--at': at } as CSSProperties}>
        <span className="chapters-line" aria-hidden="true" />
        <span className="chapters-light" aria-hidden="true" />
        <input
          type="range"
          min={0}
          max={CHAPTERS.length - 1}
          step={1}
          value={at}
          aria-label="Chapter"
          aria-valuetext={chapter ? CHAPTER_NAMES[chapter] : 'Whole life'}
          onChange={(event) => slide(event.currentTarget.value)}
          // From the whole life, pressing where the handle already rests changes no value.
          onClick={(event) => slide(event.currentTarget.value)}
        />
        {CHAPTERS.map((one) => {
          const years = yearsOf(one, map.chapters)
          return (
            <button
              key={one}
              type="button"
              className="chapters-stop"
              // The arrow keys on the slider do the same.
              tabIndex={-1}
              aria-pressed={chapter === one}
              aria-label={`${CHAPTER_NAMES[one]}, ${counts[one]} ${counts[one] === 1 ? 'rune' : 'runes'}`}
              title={years ?? undefined}
              onClick={() => onSlide(one)}
            >
              {CHAPTER_NAMES[one]}
            </button>
          )
        })}
      </div>
      <button
        type="button"
        className="chapters-arrange"
        aria-expanded={arranging}
        aria-label={undated > 0 ? `When things were: ${undated} without a time` : 'When things were'}
        title="Say when things were"
        onClick={onArrange}
      >
        <Icon name="clock" size={17} />
        {undated > 0 && <span className="chapters-undated">{undated}</span>}
      </button>
    </section>
  )
}
