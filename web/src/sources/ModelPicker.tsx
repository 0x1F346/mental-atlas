import { useEffect, useState } from 'react'

import { api, type ModelChoices } from '../api/client'
import { EFFORT_SLOTS, MODEL_SLOTS, modelName, SLOT_LABELS, type ModelChoice } from './models'

type Props = {
  /** What the owner picked; a slot left out follows the default. */
  value: ModelChoice
  onChange: (next: ModelChoice) => void
  /** Open from the start, as on "Extract again"; closed on the upload form. */
  open?: boolean
}

/** A model per step for one run, with the default named in each list. */
export default function ModelPicker({ value, onChange, open = false }: Props) {
  const [choices, setChoices] = useState<ModelChoices | null>(null)

  useEffect(() => {
    let cancelled = false
    api.GET('/api/v1/model-choices').then((result) => {
      if (!cancelled && result.data) setChoices(result.data)
    })
    return () => {
      cancelled = true
    }
  }, [])

  if (!choices) return null
  const set = (slot: string, picked: string) => {
    const rest = Object.fromEntries(Object.entries(value).filter(([key]) => key !== slot))
    onChange(picked ? { ...rest, [slot]: picked } : rest)
  }
  const price = (model: string) => {
    const rates = choices.prices[model]
    return rates ? ` · $${rates.input} in, $${rates.output} out per million tokens` : ''
  }

  return (
    <details className="model-picker" open={open}>
      <summary>Models</summary>
      <p className="muted">
        Each step can use its own model. A stronger model costs more per token; the cost of each step is shown after
        the run.
      </p>
      {MODEL_SLOTS.map((slot) => (
        <label key={slot}>
          {SLOT_LABELS[slot]}
          <select value={value[slot] ?? ''} onChange={(e) => set(slot, e.target.value)}>
            <option value="">Default ({modelName(choices.defaults[slot] ?? '')})</option>
            {choices.models.map((model) => (
              <option key={model} value={model}>
                {modelName(model)}
                {price(model)}
              </option>
            ))}
          </select>
        </label>
      ))}
      {EFFORT_SLOTS.map((slot) => (
        <label key={slot}>
          {SLOT_LABELS[slot]}
          <select value={value[slot] ?? ''} onChange={(e) => set(slot, e.target.value)}>
            <option value="">Default ({choices.defaults[slot]})</option>
            {choices.efforts.map((effort) => (
              <option key={effort} value={effort}>
                {effort}
              </option>
            ))}
          </select>
        </label>
      ))}
    </details>
  )
}
