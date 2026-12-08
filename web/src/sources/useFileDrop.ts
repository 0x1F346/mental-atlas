import { useRef, useState } from 'react'
import type { DragEvent } from 'react'

function carriesFiles(event: DragEvent): boolean {
  return Array.from(event.dataTransfer?.types ?? []).includes('Files')
}

/**
 * Makes an element take a dropped file: spread `handlers` on it, and show something
 * while `over` is true. Everything a drop can do, a button or a file field inside the
 * element does as well: dropping is a shortcut, never the only way. One file at a
 * time; of several dropped together the first is taken.
 */
export function useFileDrop(onFile: (file: File) => void, disabled = false) {
  const [over, setOver] = useState(false)
  // Entering a child fires another enter before the parent's leave; count them.
  const depth = useRef(0)

  function leave() {
    depth.current = 0
    setOver(false)
  }

  const handlers = {
    onDragEnter(event: DragEvent) {
      if (disabled || !carriesFiles(event)) return
      event.preventDefault()
      depth.current += 1
      setOver(true)
    },
    onDragOver(event: DragEvent) {
      // Without this the browser opens the file instead of handing it over.
      if (carriesFiles(event)) event.preventDefault()
    },
    onDragLeave(event: DragEvent) {
      if (!carriesFiles(event)) return
      depth.current -= 1
      if (depth.current <= 0) leave()
    },
    onDrop(event: DragEvent) {
      if (!carriesFiles(event)) return
      event.preventDefault()
      leave()
      const file = event.dataTransfer.files[0]
      if (file && !disabled) onFile(file)
    },
  }
  return { over, handlers }
}
