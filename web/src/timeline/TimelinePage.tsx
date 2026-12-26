import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type CheckIn, type SignalSeries, type TimelineEntry } from '../api/client'
import EventStrip, { type StripLane } from '../charts/EventStrip'
import TimeChart, { type Series } from '../charts/TimeChart'
import SignalChart from '../signals/SignalChart'
import CalendarFeeds from './CalendarFeeds'
import { MEDICATION } from '../features'
import { kindLabel, laneOf, LANES, linkOf, monthOf, regimenMarkers, whenLine, type Lane } from './labels'

const DAY = 86_400_000
const PERIODS = [30, 90, 365] as const
// How far ahead planned things are listed.
const AHEAD_DAYS = 90
const LANE_COLORS: Record<Lane, string> = {
  sources: 'var(--chart-1)',
  events: 'var(--chart-2)',
  appointments: 'var(--text-2)',
  medication: 'var(--accent)',
  calendar: 'var(--text-3)',
  practices: 'var(--chart-2)',
  journeys: 'var(--pollen)',
  experiments: 'var(--chart-1)',
}
const dayFormat = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', year: 'numeric' })

interface Loaded {
  from: Date
  to: Date
  entries: TimelineEntry[]
  checkIns: CheckIn[]
  series: SignalSeries[]
}

function EntryRow({ entry }: { entry: TimelineEntry }) {
  const to = linkOf(entry)
  return (
    <li className="therapy-item timeline-entry" data-kind={entry.kind}>
      <p className="timeline-when muted">
        {whenLine(entry)} · {kindLabel(entry)}
        {entry.is_hypothesis && <span className="label-chip hypothesis"> Hypothesis</span>}
      </p>
      <p className="med-what">
        <span className="med-name">{to ? <Link to={to}>{entry.title}</Link> : entry.title}</span>
        {entry.detail && <span className="med-dose"> {entry.detail}</span>}
      </p>
    </li>
  )
}

/**
 * The timeline (plan v2 section 9.11): mood and the body series the owner picks above,
 * and under them what happened, on one time axis. It shows what was recorded side by
 * side and draws no conclusion from it.
 */
export default function TimelinePage() {
  const [days, setDays] = useState<(typeof PERIODS)[number]>(90)
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [failed, setFailed] = useState(false)
  const [hidden, setHidden] = useState<Set<Lane>>(new Set())
  // The body series drawn above the line. Until the owner chooses: the first one switched on.
  const [chosen, setChosen] = useState<Set<string> | null>(null)
  // Changes when a calendar was read or removed, so the line is asked for again.
  const [version, setVersion] = useState(0)
  const reload = useCallback(() => setVersion((value) => value + 1), [])

  useEffect(() => {
    let cancelled = false
    const to = new Date()
    const from = new Date(to.getTime() - days * DAY)
    const until = new Date(to.getTime() + AHEAD_DAYS * DAY)
    Promise.all([
      api.GET('/api/v1/timeline', { params: { query: { since: from.toISOString(), until: until.toISOString() } } }),
      api.GET('/api/v1/check-ins', { params: { query: { since: from.toISOString(), limit: 1000 } } }),
      api.GET('/api/v1/signals'),
    ])
      .then(([timeline, checkIns, signals]) => {
        if (cancelled) return
        setLoaded({
          from,
          to,
          entries: unwrap(timeline).entries,
          checkIns: unwrap(checkIns).check_ins,
          series: unwrap(signals).series,
        })
        setFailed(false)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [days, version])

  const mood: Series[] = useMemo(() => {
    const ordered = [...(loaded?.checkIns ?? [])].sort((a, b) => a.at.localeCompare(b.at))
    const points = (key: 'mood' | 'energy') => ordered.map((row) => ({ at: new Date(row.at), value: row[key] }))
    return [
      { key: 'energy', name: 'Energy', color: 'var(--chart-2)', marker: 'square', points: points('energy') },
      { key: 'mood', name: 'Mood', color: 'var(--chart-1)', marker: 'circle', points: points('mood') },
    ]
  }, [loaded])

  // Changes to what the owner takes, drawn on every chart above the line.
  // Medication is away for now (D-130): what was logged is kept and not shown.
  const entries = useMemo(
    () => (loaded?.entries ?? []).filter((entry) => MEDICATION || laneOf(entry) !== 'medication'),
    [loaded],
  )
  const markers = useMemo(() => regimenMarkers(entries), [entries])
  const span = useMemo(() => (loaded ? { from: loaded.from, to: loaded.to } : null), [loaded])
  const withValues = (loaded?.series ?? []).filter((row) => row.points > 0)
  const firstOn = withValues.find((row) => row.visible)
  const overlaid = chosen ?? new Set(firstOn ? [firstOn.key] : [])
  const shown = entries.filter((entry) => !hidden.has(laneOf(entry)))
  const now = loaded?.to.getTime() ?? 0
  const past = shown.filter((entry) => new Date(entry.at).getTime() <= now).reverse()
  const ahead = shown.filter((entry) => new Date(entry.at).getTime() > now)

  const lanes: StripLane[] = LANES.filter((one) => !hidden.has(one.lane)).map((one) => ({
    key: one.lane,
    name: one.label,
    color: LANE_COLORS[one.lane],
    marks: entries
      .filter((entry) => laneOf(entry) === one.lane)
      .map((entry) => ({ at: new Date(entry.at), title: `${kindLabel(entry)}: ${entry.title}`, hollow: entry.is_hypothesis })),
  }))

  function toggleLane(lane: Lane) {
    setHidden((before) => {
      const next = new Set(before)
      if (next.has(lane)) next.delete(lane)
      else next.add(lane)
      return next
    })
  }

  function toggleSeries(key: string) {
    const next = new Set(overlaid)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    setChosen(next)
  }

  // Past entries under a heading for each month, newest first.
  const months: { month: string; entries: TimelineEntry[] }[] = []
  for (const entry of past) {
    const month = monthOf(entry)
    const last = months[months.length - 1]
    if (last && last.month === month) last.entries.push(entry)
    else months.push({ month, entries: [entry] })
  }

  return (
    <main className="page therapy-page timeline-page">
      <div className="mood-chart-head">
        <h1>Timeline</h1>
        <div className="mood-chart-periods" role="group" aria-label="Period">
          {PERIODS.map((period) => (
            <button
              key={period}
              type="button"
              className={period === days ? 'chip chosen' : 'chip'}
              aria-pressed={period === days}
              onClick={() => setDays(period)}
            >
              {period === 365 ? '1 year' : `${period} days`}
            </button>
          ))}
        </div>
      </div>
      <p className="lede">What you recorded and what happened, side by side. Nothing here says that one thing caused another.</p>
      {failed && (
        <p role="alert" className="error">
          Could not load the timeline.
        </p>
      )}
      {loaded && span && (
        <>
          <section aria-labelledby="timeline-mood" className="timeline-overlay">
            <h2 id="timeline-mood">Mood and energy</h2>
            {loaded.checkIns.length === 0 ? (
              <p className="muted">Nothing checked in during this period.</p>
            ) : (
              <TimeChart
                label={`Mood and energy from ${dayFormat.format(span.from)} to ${dayFormat.format(span.to)}, each from 1 (lowest) to 5 (highest).`}
                series={mood}
                from={span.from}
                to={span.to}
                ticks={[1, 2, 3, 4, 5]}
                height={180}
                markers={markers}
              />
            )}
          </section>
          {withValues.length > 0 && (
            <section aria-labelledby="timeline-signals" className="timeline-overlay">
              <h2 id="timeline-signals">Body signals</h2>
              <div className="timeline-chips" role="group" aria-label="Body signals to show">
                {withValues.map((row) => (
                  <button
                    key={row.key}
                    type="button"
                    className={overlaid.has(row.key) ? 'chip chosen' : 'chip'}
                    aria-pressed={overlaid.has(row.key)}
                    onClick={() => toggleSeries(row.key)}
                  >
                    {row.name}
                  </button>
                ))}
              </div>
              {withValues
                .filter((row) => overlaid.has(row.key))
                .map((row) => (
                  <SignalChart key={row.key} series={row} period={days} version={0} span={span} markers={markers} />
                ))}
            </section>
          )}
          <section aria-labelledby="timeline-line" className="timeline-line">
            <h2 id="timeline-line">What happened</h2>
            <div className="timeline-chips" role="group" aria-label="What to show">
              {LANES.map((one) => (
                <button
                  key={one.lane}
                  type="button"
                  className={hidden.has(one.lane) ? 'chip' : 'chip chosen'}
                  aria-pressed={!hidden.has(one.lane)}
                  onClick={() => toggleLane(one.lane)}
                >
                  {one.label}
                </button>
              ))}
            </div>
            {lanes.length > 0 && <EventStrip lanes={lanes} from={span.from} to={span.to} />}
            {ahead.length > 0 && (
              <>
                <h3>Coming up</h3>
                <ul className="therapy-list" aria-label="Coming up">
                  {ahead.map((entry) => (
                    <EntryRow key={`${entry.kind}-${entry.ref_id}-${entry.at}`} entry={entry} />
                  ))}
                </ul>
              </>
            )}
            {past.length === 0 && <p className="muted">Nothing in this period.</p>}
            {months.map((group) => (
              <div key={group.month}>
                <h3>{group.month}</h3>
                <ul className="therapy-list" aria-label={group.month}>
                  {group.entries.map((entry) => (
                    <EntryRow key={`${entry.kind}-${entry.ref_id}-${entry.at}`} entry={entry} />
                  ))}
                </ul>
              </div>
            ))}
          </section>
          <CalendarFeeds onChange={reload} />
        </>
      )}
    </main>
  )
}
