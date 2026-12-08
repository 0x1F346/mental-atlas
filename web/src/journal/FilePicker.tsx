import { useRef } from 'react'

/**
 * A button that opens the device's file chooser. With `accept="image/*"` a phone also
 * offers its camera, which is how a handwritten page is photographed.
 */
export default function FilePicker({
  label,
  fieldLabel,
  accept,
  disabled,
  onFile,
}: {
  label: string
  /** The hidden file field's name, for assistive technology and tests. */
  fieldLabel: string
  accept: string
  disabled: boolean
  onFile: (file: File) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  return (
    <>
      <button type="button" onClick={() => input.current?.click()} disabled={disabled}>
        {label}
      </button>
      <input
        ref={input}
        type="file"
        accept={accept}
        className="visually-hidden"
        aria-label={fieldLabel}
        tabIndex={-1}
        onChange={(event) => {
          const file = event.target.files?.[0]
          // Cleared, so the same file can be chosen again after a failure.
          event.target.value = ''
          if (file) onFile(file)
        }}
      />
    </>
  )
}
