import { type ReactNode, useEffect, useRef, useState } from 'react'

import { SkyContext } from './context'
import { SkyEngine } from './engine'
import { TexturePanel } from './TexturePanel'
import { tryingTexture } from './texture'

/** Holds the one sky, so the atlas and the canvas behind the app are talking about the same one. */
export function SkyProvider({ children }: { children: ReactNode }) {
  const [sky] = useState(() => new SkyEngine())
  const [trying] = useState(tryingTexture)
  return (
    <SkyContext value={sky}>
      <SkyCanvas sky={sky} />
      {children}
      {trying && <TexturePanel />}
    </SkyContext>
  )
}

function SkyCanvas({ sky }: { sky: SkyEngine }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => (ref.current ? sky.mount(ref.current) : undefined), [sky])
  return <canvas ref={ref} className="sky" aria-hidden="true" />
}
