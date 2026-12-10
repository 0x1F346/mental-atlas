import { useEffect, useRef, useState, type FormEvent } from 'react'

import { api, unwrap, type CalendarFeed } from '../api/client'
import { formatWhen } from '../therapy/labels'

const FAILURES: Record<string, string> = {
  not_a_calendar: 'What is at that address is not a calendar.',
  calendar_not_readable: 'The calendar did not let itself be read. Check that the address is the one for sharing it.',
  calendar_not_reachable: 'The calendar could not be reached.',
  calendar_too_large: 'That calendar is too large to read.',
  calendar_address_invalid: 'That address cannot be read.',
  calendar_address_not_public: 'That address is not one this app will read.',
}
const POLL_MS = 2000

export function feedLine(feed: CalendarFeed): string {
  if (feed.status === 'waiting') return 'Being read'
  if (feed.status === 'failed') return FAILURES[feed.error ?? ''] ?? 'The calendar could not be read.'
  return feed.last_fetched_at ? `Last read ${formatWhen(feed.last_fetched_at)}` : 'Read'
}

/**
 * The owner's own calendar on the timeline (D-040). The app reads the address the
 * owner gives and never writes to the calendar. Only when each thing is and its title
 * are kept.
 */
export default function CalendarFeeds({ onChange }: { onChange: () => void }) {
  const [feeds, setFeeds] = useState<CalendarFeed[]>([])
  const [url, setUrl] = useState('')
  const [name, setName] = useState('')
  const [tick, setTick] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  // The feeds that were still being read at the last look.
  const open = useRef(new Set<string>())

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    api
      .GET('/api/v1/calendar-feeds')
      .then((result) => {
        if (cancelled) return
        const listed = unwrap(result).feeds
        setFeeds(listed)
        const finished = listed.some((feed) => open.current.has(feed.id) && feed.status !== 'waiting')
        open.current = new Set(listed.filter((feed) => feed.status === 'waiting').map((feed) => feed.id))
        if (finished) onChange()
        if (open.current.size > 0) timer = setTimeout(() => setTick((value) => value + 1), POLL_MS)
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [tick, onChange])

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      return true
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not work.')
      return false
    } finally {
      setBusy(false)
      setTick((value) => value + 1)
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault()
    if (!url.trim()) return
    const saved = await run(async () => unwrap(await api.POST('/api/v1/calendar-feeds', { body: { url, name } })))
    if (saved) {
      setUrl('')
      setName('')
    }
  }

  async function readAgain(feed: CalendarFeed) {
    await run(async () =>
      unwrap(await api.POST('/api/v1/calendar-feeds/{feed_id}/refresh', { params: { path: { feed_id: feed.id } } })),
    )
  }

  async function remove(feed: CalendarFeed) {
    if (!window.confirm('Remove this calendar from the timeline? Your calendar itself is not touched.')) return
    const done = await run(async () => {
      const answer = await api.DELETE('/api/v1/calendar-feeds/{feed_id}', { params: { path: { feed_id: feed.id } } })
      if (!answer.response.ok) throw new Error('Could not remove it.')
    })
    if (done) onChange()
  }

  return (
    <section aria-labelledby="calendar-feeds-heading" className="therapy-section">
      <h2 id="calendar-feeds-heading">Your calendar</h2>
      <p className="muted">
        Give the address your calendar offers for sharing it (often called a secret or private address, ending in .ics). It is read, never
        written to. Only the time and title of each thing are kept, and none of it is given to Ljós. It is read again when you ask.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <ul className="therapy-list" aria-label="Your calendars">
        {feeds.map((feed) => (
          <li key={feed.id} className="therapy-item">
            <p className="med-what">
              <span className="med-name">{feed.name || feed.host}</span> {feed.name && <span className="muted">{feed.host}</span>}
            </p>
            <p className={feed.status === 'failed' ? 'error' : 'muted'} role={feed.status === 'waiting' ? 'status' : undefined}>
              {feedLine(feed)}
            </p>
            <div className="row therapy-actions">
              <button type="button" className="quiet small" disabled={busy || feed.status === 'waiting'} onClick={() => readAgain(feed)}>
                Read again
              </button>
              <button type="button" className="quiet small danger" disabled={busy} onClick={() => remove(feed)}>
                Remove
              </button>
            </div>
          </li>
        ))}
      </ul>
      <details className="therapy-earlier">
        <summary>Add a calendar</summary>
        <form className="stack med-add" onSubmit={add} aria-label="Add a calendar">
          <label>
            Calendar address
            <input type="text" inputMode="url" autoComplete="off" value={url} onChange={(event) => setUrl(event.target.value)} required />
          </label>
          <label>
            Name (optional)
            <input type="text" value={name} maxLength={80} onChange={(event) => setName(event.target.value)} />
          </label>
          <div className="row">
            <button type="submit" disabled={busy || !url.trim()}>
              Add this calendar
            </button>
          </div>
        </form>
      </details>
    </section>
  )
}
