import { useState } from 'react'

import { areaCss } from '../cosmos/areas'
import { Icon, typeIcon } from '../icons'
import ChapterChips from './ChapterChips'
import ChapterYears from './ChapterYears'
import { withoutTime } from './chapters'
import { sendChapters } from './placing'
import type { Chapter, MapDocument } from './types'
import { useItemChange } from './useItemChange'

const AT_ONCE = 12

/** The chapters ticked for each rune, by its id. */
export type Ticked = ReadonlyMap<string, readonly Chapter[]>

/** Says when things were: the years of the chapters, and the runes nobody has given a time to. */
export default function ChapterCard({
  map,
  chosen,
  onChosen,
  onChanged,
  onSelectNode,
  onClose,
}: {
  map: MapDocument
  /** What has been ticked and not saved yet. The page keeps it, so closing the card loses nothing. */
  chosen: Ticked
  onChosen: (chosen: Ticked) => void
  /** Called after a change was saved, to load the map again. */
  onChanged: () => void
  onSelectNode: (id: string) => void
  onClose: () => void
}) {
  const waiting = withoutTime(map)
  const [many, setMany] = useState(AT_ONCE)
  const change = useItemChange()
  // What has left the list since it was ticked is not sent again.
  const ready = waiting.flatMap((mark) => {
    const chapters = chosen.get(mark.id)
    return chapters && chapters.length > 0 ? [[mark.id, chapters] as const] : []
  })

  async function save() {
    const applied = await change.run(() => sendChapters(ready))
    if (applied) onChosen(new Map())
    // Some may have been placed before one failed.
    onChanged()
  }

  return (
    <aside className="evidence-panel chapter-card" aria-label="When things were">
      <header className="panel-head">
        <div className="panel-kicker">
          <p className="kind">Chapters</p>
          <button type="button" className="icon-button close" onClick={onClose} aria-label="Close the panel">
            <Icon name="close" size={20} />
          </button>
        </div>
        <h2>When things were</h2>
        <p className="muted">
          A rune is in every chapter it was lived in. Give the year you were born, and anything said with a date or an
          age finds its own. Your word comes first, and the rest waits here.
        </p>
      </header>
      <section className="panel-section" aria-label="Your years">
        <ChapterYears
          key={`${map.chapters.birth_year}:${map.chapters.adolescence_from}:${map.chapters.adulthood_from}`}
          set={map.chapters}
          onSaved={onChanged}
        />
      </section>
      <section className="panel-section" aria-label="Without a time">
        <h3>Without a time{waiting.length > 0 ? ` · ${waiting.length}` : ''}</h3>
        {waiting.length === 0 ? (
          <p className="muted">Everything in your atlas has its time.</p>
        ) : (
          <p className="muted">These show quietly under Adulthood. Choose as many chapters as each was part of.</p>
        )}
        <ul className="undated">
          {waiting.slice(0, many).map((mark) => (
            <li key={mark.id}>
              <button type="button" className="undated-name" onClick={() => onSelectNode(mark.id)}>
                <span className="here-glyph" style={{ color: areaCss(mark.life_area) }}>
                  <Icon name={typeIcon(mark.type)} size={17} />
                </span>
                {mark.name}
              </button>
              {mark.is_hypothesis && <span className="tag hypothesis">Hypothesis</span>}
              <ChapterChips
                chosen={chosen.get(mark.id) ?? []}
                onChange={(chapters) => onChosen(new Map(chosen).set(mark.id, chapters))}
                label={`When was ${mark.name}?`}
                disabled={change.pending}
              />
            </li>
          ))}
        </ul>
        {waiting.length > many && (
          <button type="button" className="linklike" onClick={() => setMany(many + AT_ONCE * 2)}>
            Show more
          </button>
        )}
        {change.error && (
          <p role="alert" className="error">
            {change.error.message}
          </p>
        )}
      </section>
      {(ready.length > 0 || change.pending) && (
        <p className="undated-save">
          <button type="button" disabled={change.pending} onClick={save}>
            {change.pending ? 'Saving…' : `Save ${ready.length}`}
          </button>
        </p>
      )}
    </aside>
  )
}
