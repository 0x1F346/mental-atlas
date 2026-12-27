import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import { api, unwrap, type Contact } from '../api/client'
import { CONTACT_SECTIONS, fill, isEmpty, readPlan, type FullPlan } from './plan'
import Reach from './Reach'

const LINE_SECTIONS = [
  { key: 'what_helps', title: 'What helps', hint: 'One thing to a line.' },
  { key: 'what_to_avoid', title: 'What to avoid', hint: 'One thing to a line.' },
] as const

type Draft = {
  what_helps: string
  what_to_avoid: string
  people: Contact[]
  professionals: Contact[]
  crisis_lines: Contact[]
}

function toDraft(plan: FullPlan): Draft {
  return { ...plan, what_helps: plan.what_helps.join('\n'), what_to_avoid: plan.what_to_avoid.join('\n') }
}

function lines(text: string): string[] {
  return text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
}

/**
 * The bad-day plan (plan v2 section 8.8): plain words the owner wrote when well, shown
 * as they wrote them. No model reads or writes this page, and no number is pre-filled.
 */
export default function PlanPage() {
  const [plan, setPlan] = useState<FullPlan | null>(null)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    readPlan()
      .then((found) => {
        if (cancelled) return
        const full = fill(found.sections)
        setPlan(full)
        if (isEmpty(full)) setDraft(toDraft(full))
      })
      .catch(() => {
        if (!cancelled) setError('Could not load your plan.')
      })
    return () => {
      cancelled = true
    }
  }, [])

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!draft) return
    setSaving(true)
    setError(null)
    try {
      const saved = unwrap(
        await api.PUT('/api/v1/safety-plan', {
          body: { ...draft, what_helps: lines(draft.what_helps), what_to_avoid: lines(draft.what_to_avoid) },
        }),
      )
      const full = fill(saved.sections)
      setPlan(full)
      setDraft(isEmpty(full) ? toDraft(full) : null)
    } catch {
      setError('Could not save your plan. What you wrote is still here.')
    } finally {
      setSaving(false)
    }
  }

  function setRow(key: (typeof CONTACT_SECTIONS)[number]['key'], index: number, change: Partial<Contact>) {
    setDraft((before) =>
      before && { ...before, [key]: before[key].map((row, at) => (at === index ? { ...row, ...change } : row)) },
    )
  }

  return (
    <main className="plan">
      <header className="plan-head">
        <h1>Bad Day Plan</h1>
        {plan && !draft && (
          <button type="button" className="quiet small" onClick={() => setDraft(toDraft(plan))}>
            Edit
          </button>
        )}
      </header>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}

      {plan && !draft && (
        <div className="plan-view">
          {LINE_SECTIONS.filter((section) => plan[section.key].length > 0).map((section) => (
            <section key={section.key} aria-label={section.title}>
              <h2>{section.title}</h2>
              <ul>
                {plan[section.key].map((line, index) => (
                  <li key={index}>{line}</li>
                ))}
              </ul>
            </section>
          ))}
          {CONTACT_SECTIONS.filter((section) => plan[section.key].length > 0).map((section) => (
            <section key={section.key} aria-label={section.title}>
              <h2>{section.title}</h2>
              <ul className="plan-contact-list">
                {plan[section.key].map((row, index) => (
                  <li key={index}>
                    <span className="plan-contact-name">{row.name}</span>
                    {row.how_to_reach && (
                      <span className="plan-contact-reach">
                        <Reach text={row.how_to_reach} name={row.name} />
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}

      {draft && (
        <form className="plan-form" onSubmit={save}>
          {plan && isEmpty(plan) && (
            <p className="plan-intro">
              Write this on a good day, for a bad one. It is shown back to you exactly as you write it. Enter the
              emergency and crisis numbers for where you live yourself, and check them.
            </p>
          )}
          {LINE_SECTIONS.map((section) => (
            <label key={section.key} className="plan-field">
              <span className="plan-field-title">{section.title}</span>
              <span className="plan-hint">{section.hint}</span>
              <textarea
                rows={4}
                value={draft[section.key]}
                onChange={(event) => setDraft({ ...draft, [section.key]: event.target.value })}
              />
            </label>
          ))}
          {CONTACT_SECTIONS.map((section) => (
            <fieldset key={section.key} className="plan-field">
              <legend className="plan-field-title">{section.title}</legend>
              {draft[section.key].map((row, index) => (
                <div key={index} className="plan-row">
                  <input
                    aria-label={`${section.title}: name ${index + 1}`}
                    placeholder="Name"
                    value={row.name}
                    onChange={(event) => setRow(section.key, index, { name: event.target.value })}
                  />
                  <input
                    aria-label={`${section.title}: how to reach ${index + 1}`}
                    placeholder="How to reach them"
                    value={row.how_to_reach ?? ''}
                    onChange={(event) => setRow(section.key, index, { how_to_reach: event.target.value })}
                  />
                  <button
                    type="button"
                    className="quiet small"
                    aria-label={`Remove ${row.name || 'this row'}`}
                    onClick={() =>
                      setDraft({ ...draft, [section.key]: draft[section.key].filter((_, at) => at !== index) })
                    }
                  >
                    Remove
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="quiet small"
                onClick={() =>
                  setDraft({ ...draft, [section.key]: [...draft[section.key], { name: '', how_to_reach: '' }] })
                }
              >
                {section.add}
              </button>
            </fieldset>
          ))}
          <div className="plan-actions">
            <button type="submit" disabled={saving}>
              Save plan
            </button>
            {plan && !isEmpty(plan) && (
              <button type="button" className="quiet" onClick={() => setDraft(null)} disabled={saving}>
                Cancel
              </button>
            )}
          </div>
        </form>
      )}
    </main>
  )
}
