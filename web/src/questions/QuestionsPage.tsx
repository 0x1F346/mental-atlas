import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, unwrap, type Question } from '../api/client'
import { formatDate, KIND_LABELS } from '../sources/labels'
import QuestionCard, { type Outcome } from './QuestionCard'

/** What the pipeline would like to ask about what the owner added (D-148). */
export default function QuestionsPage() {
  const [questions, setQuestions] = useState<Question[] | null>(null)
  const [failed, setFailed] = useState(false)
  // What was done with each on this page, so that a card can say so where it was.
  const [done, setDone] = useState<Record<string, Outcome>>({})

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/questions')
      .then((result) => !cancelled && setQuestions(unwrap(result)))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [])

  const settle = useCallback((id: string, outcome: Outcome) => setDone((before) => ({ ...before, [id]: outcome })), [])

  return (
    <main className="page questions-page">
      <h1>Questions for you</h1>
      <p className="lede">
        Things that would help to understand what you added. Answer the ones you want to, in your own words. What you
        write is read like anything else you add, and waits for you in <Link to="/review">Review</Link>.
      </p>
      {failed && (
        <p role="alert" className="error">
          Could not load the questions.
        </p>
      )}
      {questions?.length === 0 && <p className="muted">There is nothing to ask right now.</p>}
      {bySource(questions ?? []).map(([source, asked]) => (
        <section key={source.source_id} aria-label={source.source_title} className="question-group">
          <h2>
            <Link to={`/sources/${source.source_id}`}>{source.source_title}</Link>
          </h2>
          <p className="muted">
            {KIND_LABELS[source.source_kind]} · {formatDate(source.occurred_at)}
          </p>
          {asked.map((question) => (
            <QuestionCard key={question.id} question={question} outcome={done[question.id]} onDone={settle} />
          ))}
        </section>
      ))}
    </main>
  )
}

/** The questions about each source together, in the order they came. */
function bySource(questions: Question[]): [Question, Question[]][] {
  const groups = new Map<string, Question[]>()
  for (const question of questions) {
    groups.set(question.source_id, [...(groups.get(question.source_id) ?? []), question])
  }
  return [...groups.values()].flatMap((group) => (group[0] ? [[group[0], group]] : []))
}
