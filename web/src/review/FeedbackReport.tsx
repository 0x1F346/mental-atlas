import { useState } from 'react'

import { api, unwrap } from '../api/client'
import { useSaving } from '../signals/useSaving'

/** The report on the pipeline's work (D-179): read here first, then downloaded to share. */
export default function FeedbackReport() {
  const [report, setReport] = useState<string | null>(null)
  const { busy, error, run } = useSaving()

  function download() {
    if (report === null) return
    const url = URL.createObjectURL(new Blob([report], { type: 'text/markdown' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'review-report.md'
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <section className="card stack feedback-report" aria-labelledby="feedback-report">
      <h2 id="feedback-report">A report to share</h2>
      <p>
        Your verdicts, your reasons, your notes and what you said was missed, for whoever works on the pipeline. It holds
        no quotes, no titles and nothing from your atlas. Your notes are in it word for word, so read it first and look
        for names.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <div className="row">
        <button
          type="button"
          className={report === null ? undefined : 'quiet'}
          disabled={busy}
          onClick={() => run(async () => setReport(unwrap(await api.GET('/api/v1/review/feedback')).markdown))}
        >
          {report === null ? 'Read the report' : 'Make it again'}
        </button>
        {report !== null && (
          <button type="button" onClick={download}>
            Download
          </button>
        )}
      </div>
      {report !== null && (
        <pre tabIndex={0} role="region" aria-label="The report">
          {report}
        </pre>
      )}
    </section>
  )
}
