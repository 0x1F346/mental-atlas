import { useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap } from '../api/client'
import Legend from '../map/Legend'

/** The whole of the app on one page, for whoever wants to read it (D-153). */
export default function HowPage() {
  const [again, setAgain] = useState<'asked' | 'failed' | null>(null)

  async function hintsAgain() {
    try {
      unwrap(await api.PUT('/api/v1/settings', { body: { review_modes: {}, hints_seen: [] } }))
      setAgain('asked')
    } catch {
      setAgain('failed')
    }
  }

  return (
    <main className="page how-page">
      <h1>How this works</h1>
      <p className="lede">
        You talk, write or record. What you say is read, you check what was found, and it becomes an atlas of your inner
        life that grows with you.
      </p>

      <section>
        <h2>Put something in</h2>
        <p>
          “Add to your atlas” holds every way in: a check-in, the journal, a recording, a therapy session, body signals.
          Start with whatever is easiest. One page is enough for a first few runes.
        </p>
      </section>

      <section>
        <h2>Check what was found</h2>
        <p>
          What was found waits in <Link to="/review">Review</Link>, each thing beside the words it came from. Approve
          it, change it, or reject it: one kind of thing at a time, ten to a page. What seems to come from the same
          place is one rune, and you can take anything out of it again. Review may also suggest changes to what is
          already in your atlas, such as something that is over now. Unless you switched Review off in Settings, nothing
          is added or changed until you say so.
        </p>
        <p>
          Anything found can carry a note from you, such as “too strong”, and at the foot of a review you can say what
          was missed. <Link to="/review/quality">Review quality</Link> puts these in a report, without quotes, for whoever
          works on the pipeline.
        </p>
        <p>
          Sometimes there are questions afterwards, under “For today”. Answer the ones you like. Putting one away is
          fine.
        </p>
      </section>

      <section>
        <h2>Read the atlas</h2>
        <p>
          From far away you see the parts of your life. Go into one to see its constellations, and into a constellation
          to see its runes. Press a rune for the words behind it and what it is connected to. The slider shows one
          chapter of your life at a time.
        </p>
        <Legend />
      </section>

      <section>
        <h2>Let it change</h2>
        <p>
          When something is over, press its rune and mark it as past or resolved under “Where it stands”. It stays,
          faintly, so that you can see how far you have come. “Everything” in the filters brings it all back to full light. Anything can be
          edited or deleted, and a deleted thing can be restored.
        </p>
      </section>

      <section>
        <h2>Talk about it</h2>
        <p>
          Ljós is on every page. He knows your atlas, says nothing about you that it does not hold, and never
          changes it. “Ask Ljós” on any card begins with that. In <Link to="/settings">Settings</Link> you can choose
          what he leans on, and what he should leave alone.
        </p>
        <p>
          He is not a therapist, and he is a program. For a hard day there is the <Link to="/plan">Bad Day Plan</Link>.
        </p>
      </section>

      <section>
        <h2>On your phone</h2>
        <p>
          The app on a phone shows this same atlas and keeps nothing of it, so your computer has to be on. A phone that is
          lost is signed out in <Link to="/settings">Settings</Link>, under “Your phones”.
        </p>
      </section>

      <section>
        <h2>The hints</h2>
        <p>
          <button type="button" className="quiet" onClick={hintsAgain}>
            Show the hints again
          </button>
        </p>
        {again === 'asked' && <p role="status">They are back on your atlas, one at a time.</p>}
        {again === 'failed' && (
          <p role="alert" className="error">
            That did not save.
          </p>
        )}
      </section>
    </main>
  )
}
