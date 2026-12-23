import { useState } from 'react'

import { NO_TEXTURE, SUGGESTED, texture, type Texture } from './texture'

const DIALS: { key: keyof Texture; label: string; min: number; max: number; step: number; hint: string }[] = [
  { key: 'grain', label: 'Grain', min: 0, max: 0.4, step: 0.01, hint: 'how strong the specks are' },
  { key: 'size', label: 'Speck size', min: 1, max: 5, step: 0.25, hint: 'pixels across' },
  { key: 'speed', label: 'Shimmer', min: 0, max: 30, step: 1, hint: 'changes a second, 0 holds still' },
  { key: 'steps', label: 'Gas steps', min: 0, max: 64, step: 1, hint: '0 is smooth, low is speckled' },
  { key: 'chunk', label: 'Gas blocks', min: 1, max: 10, step: 0.5, hint: 'pixels across, 1 is soft' },
]

/** Sliders for trying a texture on the sky. Only there when the page is opened with `?texture`. */
export function TexturePanel() {
  const [now, setNow] = useState<Texture>(() => Object.assign(texture, SUGGESTED))
  const [open, setOpen] = useState(true)
  const set = (next: Texture) => setNow({ ...Object.assign(texture, next) })
  const said = DIALS.map((dial) => `${dial.label} ${now[dial.key]}`).join(' · ')
  return (
    <aside className="texture-panel glass no-print" aria-label="Texture, a trial">
      <div className="texture-head">
        <strong>Texture (trial)</strong>
        <button type="button" className="link" onClick={() => setOpen(!open)}>
          {open ? 'Hide' : 'Show'}
        </button>
      </div>
      {open && (
        <>
          {DIALS.map((dial) => (
            <label key={dial.key}>
              <span>
                {dial.label} <em>{dial.hint}</em>
              </span>
              <input
                type="range"
                min={dial.min}
                max={dial.max}
                step={dial.step}
                value={now[dial.key]}
                onChange={(event) => set({ ...now, [dial.key]: Number(event.target.value) })}
              />
              <output>{now[dial.key]}</output>
            </label>
          ))}
          <div className="texture-head">
            <button type="button" className="link" onClick={() => set(SUGGESTED)}>
              Suggested
            </button>
            <button type="button" className="link" onClick={() => set(NO_TEXTURE)}>
              Off
            </button>
          </div>
          <p className="texture-said">{said}</p>
        </>
      )}
    </aside>
  )
}
