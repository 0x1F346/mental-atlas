import { useState } from 'react'

import ChapterChips from './ChapterChips'
import { CHAPTERS } from './chapters'
import { sendChapters } from './placing'
import type { Chapter, NodeDetail } from './types'
import { useItemChange } from './useItemChange'

const WHY: Record<NodeDetail['placed_by'], string> = {
  owner: 'You said so.',
  said: 'From what was said about when it was.',
  none: 'Nothing says when this was. It shows quietly under Adulthood until you say.',
}

/** Which chapters a concept is in, what says so, and the owner's own word on it. */
export default function WhenWasThis({
  node,
  onPlaced,
}: {
  node: NodeDetail
  /** Called once it has been put there. Empty when it was given back to what was said. */
  onPlaced: (chapters: Chapter[]) => void
}) {
  const [chosen, setChosen] = useState<readonly Chapter[]>(node.chapters)
  const change = useItemChange()
  const changed = CHAPTERS.some((one) => chosen.includes(one) !== node.chapters.includes(one))

  async function save(chapters: readonly Chapter[]) {
    if (await change.run(() => sendChapters([[node.id, chapters]]))) onPlaced([...chapters])
  }

  return (
    <section className="panel-section when" aria-label="When this was">
      <h3>When this was</h3>
      <ChapterChips chosen={chosen} onChange={setChosen} label="Chapters" disabled={change.pending} />
      <p className="muted">{WHY[node.placed_by]}</p>
      {changed && chosen.length > 0 && (
        <p className="row">
          <button type="button" className="small" disabled={change.pending} onClick={() => save(chosen)}>
            {change.pending ? 'Saving…' : 'Save'}
          </button>
          <button type="button" className="quiet small" disabled={change.pending} onClick={() => setChosen(node.chapters)}>
            Cancel
          </button>
        </p>
      )}
      {node.placed_by === 'owner' && (!changed || chosen.length === 0) && (
        <button type="button" className="linklike" disabled={change.pending} onClick={() => save([])}>
          Go by what was said instead
        </button>
      )}
      {change.error && (
        <p role="alert" className="error">
          {change.error.message}
        </p>
      )}
    </section>
  )
}
