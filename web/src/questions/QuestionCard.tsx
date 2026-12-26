import { type FormEvent, useId, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, ApiFailure, unwrap, type Question } from '../api/client'
import { Icon, typeIcon } from '../icons'
import { drafts } from './drafts'

export type Outcome = 'answered' | 'dismissed'

interface Props {
  question: Question
  /** What was done with it on this page, if anything. */
  outcome: Outcome | undefined
  onDone: (id: string, outcome: Outcome) => void
}

/** One question: what it is about, a box to answer it in, and a way to put it away. */
export default function QuestionCard({ question, outcome, onDone }: Props) {
  const id = useId()
  const [answer, setAnswer] = useState(() => drafts.get(question.id) ?? '')
  const [reason, setReason] = useState('')
  const [declining, setDeclining] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const params = { path: { question_id: question.id } }

  async function send(request: () => Promise<unknown>, result: Outcome) {
    setBusy(true)
    setError(null)
    try {
      await request()
      drafts.delete(question.id)
      onDone(question.id, result)
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : 'That did not go through. Nothing was lost.')
    } finally {
      setBusy(false)
    }
  }

  function write(text: string) {
    setAnswer(text)
    drafts.set(question.id, text)
  }

  function submitAnswer(event: FormEvent) {
    event.preventDefault()
    void send(
      async () => unwrap(await api.POST('/api/v1/questions/{question_id}/answer', { params, body: { text: answer } })),
      'answered',
    )
  }

  function submitDismissal(event: FormEvent) {
    event.preventDefault()
    void send(
      async () =>
        unwrap(await api.POST('/api/v1/questions/{question_id}/dismiss', { params, body: { reason: reason || null } })),
      'dismissed',
    )
  }

  return (
    <article className="question-card" aria-labelledby={`${id}-text`}>
      <h3 id={`${id}-text`}>{question.text}</h3>
      <p className="question-about">
        {question.concepts.map((concept) => (
          <Link key={concept.id} to={`/atlas?node=${concept.id}`} className="chip concept-chip">
            <Icon name={typeIcon(concept.type)} size={14} /> {concept.name}
            {concept.is_hypothesis && <span className="cited-guess"> (a guess)</span>}
          </Link>
        ))}
      </p>
      {outcome ? (
        <p role="status" className="muted">
          {outcome === 'answered' ? 'Thank you. Your answer is being read, like anything else you add.' : 'Put away.'}
        </p>
      ) : declining ? (
        <form onSubmit={submitDismissal}>
          <label htmlFor={`${id}-reason`}>Why not, if you want to say</label>
          <input id={`${id}-reason`} value={reason} maxLength={300} onChange={(event) => setReason(event.target.value)} />
          <div className="row">
            <button type="submit" className="quiet" disabled={busy}>
              Put it away
            </button>
            <button type="button" className="linklike" onClick={() => setDeclining(false)}>
              Keep it
            </button>
          </div>
        </form>
      ) : (
        <form onSubmit={submitAnswer}>
          <label htmlFor={`${id}-answer`} className="visually-hidden">
            Your answer
          </label>
          <textarea
            id={`${id}-answer`}
            rows={3}
            maxLength={20000}
            placeholder="In your own words"
            value={answer}
            onChange={(event) => write(event.target.value)}
          />
          <div className="row">
            <button type="submit" disabled={busy || !answer.trim()}>
              Answer
            </button>
            <button type="button" className="quiet" disabled={busy} onClick={() => setDeclining(true)}>
              Not this one
            </button>
          </div>
        </form>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </article>
  )
}
