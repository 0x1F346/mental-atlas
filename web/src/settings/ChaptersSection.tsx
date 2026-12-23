import { useEffect, useState } from 'react'

import { api, unwrap, type Schemas } from '../api/client'
import ChapterYears from '../map/ChapterYears'

/** When the chapters of the owner's life were: the same form as over the map. */
export default function ChaptersSection() {
  const [set, setSet] = useState<Schemas['ChaptersOut'] | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/chapters')
      .then((result) => !cancelled && setSet(unwrap(result)))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <section aria-labelledby="chapters-heading" className="settings-section">
      <h2 id="chapters-heading">Chapters of your life</h2>
      <p className="muted">
        The slider over your atlas shows one chapter at a time. With the year you were born, anything said with a date
        finds its chapter. Leave it empty, and only ages and words such as “in high school” do.
      </p>
      {failed && (
        <p role="alert" className="error">
          Could not load your chapters.
        </p>
      )}
      {set && <ChapterYears set={set} onSaved={setSet} />}
    </section>
  )
}
