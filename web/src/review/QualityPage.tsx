import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type QualityCounts, type QualityReport, type ReviewChange } from '../api/client'
import type { NodeType } from '../api/generated/vocabulary'
import { TYPE_LABELS } from '../map/appearance'
import { formatDate, KIND_LABELS } from '../sources/labels'
import { CHANGE_LABELS } from './ChangeCard'
import FeedbackReport from './FeedbackReport'
import { REASON_LABELS } from './labels'

const ITEM_LABELS: Record<string, string> = {
  node: 'Concepts',
  change: 'Suggested changes',
  edge: 'Relationships',
  statement: 'Statements',
  evidence: 'Quote links',
}

const COLUMNS: [keyof QualityCounts, string][] = [
  ['approved', 'Approved'],
  ['edited', 'Edited'],
  ['rejected', 'Rejected'],
  ['changed_after', 'Changed later'],
  ['deleted_after', 'Deleted later'],
]

/** Rejected and edited as a share of everything reviewed; empty when nothing was. */
function rejectRate(counts: QualityCounts): string {
  const reviewed = counts.approved + counts.edited + counts.rejected
  if (reviewed === 0) return '—'
  return `${Math.round(((counts.rejected + counts.edited) / reviewed) * 100)}%`
}

function sourceLabel(source: QualityReport['by_source'][number]): string {
  return `${source.title} · ${KIND_LABELS[source.kind]} · ${formatDate(source.occurred_at)}`
}

function Table({ caption, rows }: { caption: string; rows: [string, QualityCounts][] }) {
  if (rows.length === 0) return null
  return (
    <table className="quality-table">
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col" />
          {COLUMNS.map(([, label]) => (
            <th key={label} scope="col">
              {label}
            </th>
          ))}
          <th scope="col">Changed in review</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([label, counts]) => (
          <tr key={label}>
            <th scope="row">{label}</th>
            {COLUMNS.map(([key]) => (
              <td key={key}>{counts[key]}</td>
            ))}
            <td>{rejectRate(counts)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** Whether each source made the atlas larger or made what was there clearer. */
function Outcomes({ report }: { report: QualityReport }) {
  const titles = new Map(report.by_source.map((source) => [source.source_id, sourceLabel(source)]))
  if (report.outcomes.length === 0) return null
  return (
    <table className="quality-table">
      <caption>What became of the runes found in each source</caption>
      <thead>
        <tr>
          <th scope="col" />
          <th scope="col">Found</th>
          <th scope="col">Joined one that was there</th>
          <th scope="col">New</th>
          <th scope="col">Rejected</th>
        </tr>
      </thead>
      <tbody>
        {report.outcomes.map((outcome) => (
          <tr key={outcome.source_id}>
            <th scope="row">{titles.get(outcome.source_id)}</th>
            <td>{outcome.found}</td>
            <td>{outcome.joined}</td>
            <td>{outcome.new}</td>
            <td>{outcome.rejected}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** How often the owner had to correct what was drawn from their sources. Counts only. */
export default function QualityPage() {
  const [report, setReport] = useState<QualityReport | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    api
      .GET('/api/v1/review/quality')
      .then((result) => setReport(unwrap(result)))
      .catch(() => setFailed(true))
  }, [])

  return (
    <main className="page quality-page">
      <p className="muted">
        <Link to="/review">Review</Link>
      </p>
      <h1>Review quality</h1>
      <p className="lede">
        What you approved, edited and rejected in review, and what you changed or deleted later. When little is
        changed for a kind of source, you could switch its review off in <Link to="/settings">Settings</Link>.
      </p>
      <FeedbackReport />
      {failed && (
        <p role="alert" className="error">
          Could not load the counts.
        </p>
      )}
      {report && (
        <>
          <Table caption="Everything" rows={[['All items', report.total]]} />
          <Table
            caption="By item"
            rows={report.by_item_kind.map((g) => [ITEM_LABELS[g.key] ?? g.key, g] as [string, QualityCounts])}
          />
          <Table
            caption="By concept type"
            rows={report.by_concept_type.map(
              (g) => [TYPE_LABELS[g.key as NodeType] ?? 'Unknown', g] as [string, QualityCounts],
            )}
          />
          {report.by_change.length > 0 && (
            <Table
              caption="Suggested changes to what was already there"
              rows={report.by_change.map((g) => [CHANGE_LABELS[g.key as ReviewChange['action']] ?? g.key, g] as [string, QualityCounts])}
            />
          )}
          <Table
            caption="By source"
            rows={report.by_source.map((source) => [sourceLabel(source), source] as [string, QualityCounts])}
          />
          <Outcomes report={report} />
          <Table
            caption="By week"
            rows={report.by_week.map((w) => [`Week of ${formatDate(w.week_of)}`, w] as [string, QualityCounts])}
          />
          {report.by_reason.length > 0 && (
            <table className="quality-table">
              <caption>Reasons given</caption>
              <tbody>
                {report.by_reason.map((r) => (
                  <tr key={r.reason}>
                    <th scope="row">{REASON_LABELS[r.reason]}</th>
                    <td>{r.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </main>
  )
}
