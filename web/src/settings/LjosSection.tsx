import type { Settings } from '../api/client'

type Framework = Settings['companion_framework']

const FRAMEWORKS: { key: Framework; name: string; says: string }[] = [
  { key: 'none', name: 'None', says: 'He goes by what you say and what your atlas holds.' },
  {
    key: 'psychodynamic',
    name: 'Psychodynamic',
    says: 'How the past lives on in the present: what comes back, and what is turned away from.',
  },
  {
    key: 'cbt',
    name: 'Cognitive behavioural (CBT)',
    says: 'How a situation, a thought, a feeling and what you do set each other off.',
  },
  {
    key: 'ifs',
    name: 'Inner parts (IFS)',
    says: 'The different sides of you, and what each of them is trying to protect.',
  },
  {
    key: 'person_centred',
    name: 'Person-centred',
    says: 'You are the one who knows. He follows, and helps you hear yourself.',
  },
  {
    key: 'act',
    name: 'Acceptance and commitment (ACT)',
    says: 'Making room for what is hard, and moving towards what matters to you.',
  },
]

interface Props {
  /** Null while the settings are loading. */
  chosen: Framework | null
  onChoose: (framework: Framework) => void
}

/** The way of understanding people that Ljós leans on (D-152). */
export default function LjosSection({ chosen, onChoose }: Props) {
  return (
    <section aria-labelledby="ljos-heading" className="settings-section">
      <h2 id="ljos-heading">Ljós</h2>
      <p className="muted">
        He can lean on one way of understanding people when you talk, and when he asks about something you added. It is
        one possible reading and he offers it as that. Your atlas stays as it is, and he is still not a therapist.
      </p>
      <div className="settings-list" role="radiogroup" aria-label="The framework Ljós leans on">
        {FRAMEWORKS.map(({ key, name, says }) => (
          <label key={key} className="inline settings-choice">
            <input
              type="radio"
              name="framework"
              checked={chosen === key}
              disabled={chosen === null}
              onChange={() => onChoose(key)}
            />
            <span>
              {name}
              <span className="muted">{says}</span>
            </span>
          </label>
        ))}
      </div>
    </section>
  )
}
