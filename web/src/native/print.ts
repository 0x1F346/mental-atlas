// Printing. A browser has a window for it. The phone app has none, so the page is put into a
// file of its own and offered to the phone's own sheet, which can print it, save it or send it.
import { inApp } from './app'
import { saveText } from './save'

const LOOK = `body{font:12pt/1.5 Georgia,serif;color:#111;max-width:42rem;margin:2rem auto;padding:0 1rem}
h1,h2,h3{font-weight:500;line-height:1.25}table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #ccc;padding:.3rem .5rem;text-align:left}.brief-text{white-space:pre-wrap}
.visually-hidden{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}`

export async function printPage(name: string): Promise<void> {
  const page = document.querySelector('main:not(.map-page)')
  if (!inApp || !page) {
    window.print()
    return
  }
  const copy = page.cloneNode(true) as HTMLElement
  // What the browser leaves off the paper is left out here too, and so is anything to press.
  for (const part of copy.querySelectorAll('.no-print, button, input, select, textarea, script, svg')) part.remove()
  for (const link of copy.querySelectorAll('a')) link.replaceWith(...link.childNodes)
  const file = document.implementation.createHTMLDocument(name)
  const style = file.createElement('style')
  style.textContent = LOOK
  const letters = file.createElement('meta')
  letters.setAttribute('charset', 'utf-8')
  file.head.prepend(letters)
  file.head.append(style)
  file.body.append(file.importNode(copy, true))
  await saveText(`${name}.html`, `<!doctype html>${file.documentElement.outerHTML}`, 'text/html')
}
