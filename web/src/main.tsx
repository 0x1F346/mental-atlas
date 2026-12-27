import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// Fonts are bundled, not fetched from a third party (D-023).
import '@fontsource-variable/figtree'
import '@fontsource/marcellus'
import '@fontsource-variable/newsreader/opsz.css'
import '@fontsource-variable/newsreader/opsz-italic.css'
import './index.css'
import './phone.css'
import { boot, booted } from './native/boot'

const root = document.getElementById('root')
if (!root) throw new Error('missing #root element')

// On a phone, where the atlas is has to be known before anything that asks it is loaded.
void boot()
  .then(() => import('./App.tsx'))
  .then(({ default: App }) => {
    createRoot(root).render(
      <StrictMode>
        <App />
      </StrictMode>,
    )
    booted()
  })
