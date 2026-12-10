import { useEffect, useState } from 'react'

import { api, unwrap, type SignalSeries } from '../api/client'
import type { ChartMarker } from '../charts/TimeChart'
import { regimenMarkers } from '../timeline/labels'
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
  const [markers, setMarkers] = useState<ChartMarker[]>([])
  const shown = series.filter((row) => row.visible)
  const charted = shown.length > 0

  // Changes to what the owner takes, marked on every chart. Each chart draws the
  // ones inside its own window.
  useEffect(() => {
    if (!charted) return
    let cancelled = false
    const until = new Date()
    const since = new Date(until.getTime() - 5 * 365 * 86_400_000)
    api
      .GET('/api/v1/timeline', {
        params: {
          query: {
            since: since.toISOString(),
            until: until.toISOString(),
            kinds: ['regimen_started', 'regimen_changed', 'regimen_ended'],
          },
        },
      })
      .then((result) => !cancelled && setMarkers(regimenMarkers(unwrap(result).entries)))
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [charted, version])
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
        <SignalChart key={row.key} series={row} period={period} version={version} markers={markers} />
      ))}
    </section>
  )
}
