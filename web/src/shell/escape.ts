/** Inputs that hold no words: Escape is not theirs to keep. */
const NOT_WORDS = new Set(['radio', 'checkbox', 'button', 'submit', 'reset', 'range', 'file', 'color'])

/** Whether Escape, pressed here, belongs to what it was pressed in: a box of words, or a window of its own. */
export function keepsEscape(target: EventTarget | null): boolean {
  if (!(target instanceof Element)) return false
  if (target.closest('textarea, select, [role="dialog"], [role="alertdialog"], [contenteditable="true"]')) return true
  return target instanceof HTMLInputElement && !NOT_WORDS.has(target.type)
}
