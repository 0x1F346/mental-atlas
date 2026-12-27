import { Link, useSearchParams } from 'react-router-dom'

import UploadForm from './UploadForm'

/** Adding a recording or a text, on a page of its own (D-171). `?kind=therapy_session` is how Therapy asks. */
export default function AddSourcePage() {
  const session = useSearchParams()[0].get('kind') === 'therapy_session'
  return (
    <main className="page add-source-page">
      <h1>{session ? 'Add a therapy session' : 'Add a source'}</h1>
      <p className="lede">
        {session ? 'Add the recording of a session you had.' : 'Add a recording or a text you already have.'} To record
        now, go to <Link to="/record">Record</Link>.
      </p>
      <UploadForm session={session} />
    </main>
  )
}
