import { useState } from 'react'

import { Icon, type IconName } from '../icons'
import { formatDate } from '../sources/labels'
import { inApp } from '../native/app'
import { type RecordingKind, useAppRecording } from './context'
import { keepAsJournal, keepAsSource } from './keep'
import RecordingControls from './RecordingControls'
import type { Take } from './useRecording'

interface Choice {
  kind: RecordingKind
  icon: IconName
  name: string
  says: string
  /** What a recording of this kind is called until the owner names it. */
  title: string
}

const CHOICES: Choice[] = [
  { kind: 'therapy', icon: 'therapy', name: 'Therapy session', says: 'You and your therapist', title: 'Therapy session' },
  { kind: 'journal', icon: 'journal', name: 'Voice journal', says: 'Speak an entry instead of writing it', title: 'Voice journal' },
  { kind: 'other', icon: 'mic', name: 'Something else', says: 'A thought, a dream, a note to yourself', title: 'Voice note' },
]

/** Record straight into the atlas (D-151): say what it is, record, name it, keep it or not. */
export default function RecordPage() {
  const recording = useAppRecording()
  const [agreed, setAgreed] = useState(false)
  const chosen = CHOICES.find((choice) => choice.kind === recording.kind)
  const idle = recording.stage === 'idle'

  async function send(take: Take, name: string) {
    if (recording.kind === 'journal') return `/journal/${await keepAsJournal(take, name)}`
    const kind = recording.kind === 'therapy' ? 'therapy_session' : 'voice_note'
    return `/sources/${await keepAsSource(take, kind, name)}`
  }

  return (
    <main className="page record-page">
      <h1>Record</h1>
      {idle ? (
        <fieldset className="record-kinds" aria-label="What is it?">
          {CHOICES.map((choice) => (
            <label key={choice.kind} className="record-kind">
              <input
                type="radio"
                name="record-kind"
                checked={recording.kind === choice.kind}
                onChange={() => recording.setKind(choice.kind)}
              />
              <Icon name={choice.icon} size={22} />
              <span>
                <strong>{choice.name}</strong>
                <span className="muted">{choice.says}</span>
              </span>
            </label>
          ))}
        </fieldset>
      ) : (
        <p className="lede">{chosen?.name}</p>
      )}
      {idle && chosen?.kind === 'therapy' && (
        <div className="record-consent">
          <p>
            A session holds two people’s words. Ask your therapist before you record, and tell them that a program will
            transcribe and read it.
          </p>
          <label className="inline">
            <input type="checkbox" checked={agreed} onChange={(event) => setAgreed(event.target.checked)} />
            My therapist has agreed
          </label>
        </div>
      )}
      {chosen && (
        <RecordingControls
          recording={recording}
          label={chosen.name}
          startLabel="Start recording"
          notYet={chosen.kind === 'therapy' && !agreed ? 'You can start once your therapist has agreed.' : null}
          suggestedName={`${chosen.title}, ${formatDate((recording.take?.startedAt ?? new Date()).toISOString())}`}
          send={send}
        />
      )}
      {recording.stage === 'recording' && (
        <p className="muted">
          {inApp
            ? 'You can look at other pages of the app while it records.'
            : 'You can look at other pages while it records. Keep this tab open, and on a phone keep the screen on.'}
        </p>
      )}
    </main>
  )
}
