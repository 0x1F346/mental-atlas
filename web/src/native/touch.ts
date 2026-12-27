// The small taps a phone gives back under the finger. In a browser, nothing.
import { Haptics, ImpactStyle } from '@capacitor/haptics'

import { inApp } from './app'

/** Something was chosen: a tab, a chapter, a step of a scale. */
export function tick() {
  if (inApp) void Haptics.selectionChanged().catch(() => undefined)
}

/** Something came or went: a sheet, a rune, a recording. */
export function tap() {
  if (inApp) void Haptics.impact({ style: ImpactStyle.Light }).catch(() => undefined)
}
