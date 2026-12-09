import { useEffect, useRef, useState } from 'react'

import { api, unwrap, type TopicPreference, type Topics } from '../api/client'

const CHOICES: { value: TopicPreference | ''; label: string }[] = [
  { value: '', label: 'No preference' },
  { value: 'welcome', label: 'Welcome' },
  { value: 'not_now', label: 'Not now' },
  { value: 'never', label: 'Never' },
]
const WORDS: Record<TopicPreference, string> = { welcome: 'Welcome', not_now: 'Not now', never: 'Never' }
const day = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'long', year: 'numeric' })

/** What Ljós may ask about of his own accord (plan v2 section 7: topic preferences). */
export default function TopicsSection() {
  const [topics, setTopics] = useState<Topics | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/topics')
      .then((result) => !cancelled && setTopics(unwrap(result)))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [])

  // Two choices made quickly are two requests. Only the answer to the later one is
  // shown, so an earlier answer arriving late cannot put an old state on screen.
  const latest = useRef(0)

  async function choose(scope: 'life_area' | 'node' | 'topic_key', target: string, preference: TopicPreference | null) {
    const mine = ++latest.current
    setFailed(false)
    try {
      const saved = unwrap(await api.PUT('/api/v1/topics', { body: { scope, target, preference, origin: 'settings' } }))
      if (mine === latest.current) setTopics(saved)
    } catch {
      if (mine === latest.current) setFailed(true)
    }
  }

  return (
    <section aria-labelledby="topics-heading" className="settings-section">
      <h2 id="topics-heading">What Ljós asks about</h2>
      <p className="muted">
        Ljós sometimes asks about a part of your life he knows little about. Here you say where he may. “Not now” and
        “Never” mean he will not bring it up himself. You can always bring it up, and he will listen.
      </p>
      {failed && (
        <p role="alert" className="error">
          Could not load or save this.
        </p>
      )}
      {topics && (
        <ul className="settings-list topics-list">
          {topics.areas.map((area) => (
            <li key={area.key} className="topic-row">
              <label htmlFor={`topic-${area.key}`}>{area.name}</label>
              <select
                id={`topic-${area.key}`}
                value={area.preference ?? ''}
                onChange={(event) => choose('life_area', area.key, (event.target.value || null) as TopicPreference | null)}
              >
                {CHOICES.map((choice) => (
                  <option key={choice.value} value={choice.value}>
                    {choice.label}
                  </option>
                ))}
              </select>
              {area.preference === 'not_now' && (
                <span className="topic-note">
                  {area.until
                    ? `Until ${day.format(new Date(area.until))}.`
                    : area.origin === 'conversation'
                      ? 'You said so in a conversation.'
                      : null}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {topics && topics.others.length > 0 && (
        <>
          <h3 className="topics-others">Also set</h3>
          <ul className="settings-list topics-list">
            {topics.others.map((other) => (
              <li key={`${other.scope}-${other.target}`} className="topic-row">
                <span>{other.label}</span>
                <span className="topic-note">{WORDS[other.preference]}</span>
                <button
                  type="button"
                  className="quiet small"
                  aria-label={`Lift: ${other.label}`}
                  onClick={() => choose(other.scope, other.target, null)}
                >
                  Lift
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
