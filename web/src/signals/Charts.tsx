import { useState } from 'react'

import type { SignalSeries } from '../api/client'
import SignalChart, { type Period } from './SignalChart'

const PERIODS: { label: string; days: Period }[] = [
  { label: '30 days', days: 30 },
  { label: '90 days', days: 90 },
  { label: '1 year', days: 365 },
  { label: 'Everything', days: null },
]

/** One chart for each series the owner has switched on, over one period. */
export default function Charts({ series, version }: { series: SignalSeries[]; version: number }) {
  const [period, setPeriod] = useState<Period>(90)
  const shown = series.filter((row) => row.visible)
  if (series.length === 0) return null
  return (
    <section aria-labelledby="signal-charts-heading" className="therapy-section signal-charts">
      <div className="mood-chart-head">
        <h2 id="signal-charts-heading">Charts</h2>
        {shown.length > 0 && (
          <div className="mood-chart-periods" role="group" aria-label="Period">
            {PERIODS.map((one) => (
              <button
                key={one.label}
                type="button"
                className={one.days === period ? 'chip chosen' : 'chip'}
                aria-pressed={one.days === period}
                onClick={() => setPeriod(one.days)}
              >
                {one.label}
              </button>
            ))}
          </div>
        )}
      </div>
      {shown.length === 0 && <p className="muted">No series is switched on. Choose what to chart under “Your series”.</p>}
      {shown.map((row) => (
        <SignalChart key={row.key} series={row} period={period} version={version} />
      ))}
    </section>
  )
}
