// Whether the music plays is the owner's choice, kept with their other settings (D-125).
import { api, unwrap } from '../api/client'

/** True unless the owner has turned the music off. Where that cannot be read, nothing sounds. */
export async function musicWanted(): Promise<boolean> {
  try {
    return unwrap(await api.GET('/api/v1/settings')).music === true
  } catch {
    return false
  }
}

/** Remembers that the owner turned the music on or off. */
export function keepChoice(on: boolean) {
  // No source kind is named, so how each is reviewed stays as it is.
  void api.PUT('/api/v1/settings', { body: { music: on, review_modes: {} } }).catch(() => undefined)
}
