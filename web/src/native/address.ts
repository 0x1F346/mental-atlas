// Where the owner's atlas is. The phone app is only the screens: what they show stays on the
// computer the owner keeps it on, and the app is told its address once (D-181).

/** Only on the phone itself or through a cable to the computer, where nobody is in between. */
const HERE = new Set(['localhost', '127.0.0.1'])

export type Address = { ok: true; base: string } | { ok: false; why: string }

/**
 * Reads an address as it was typed. Everything that is said here is private, so it has to be
 * a safe (https) address, unless it is this device itself.
 */
export function readAddress(typed: string): Address {
  const text = typed.trim()
  if (!text) return { ok: false, why: 'Write the address of your atlas.' }
  const plain = /^(localhost|127\.0\.0\.1)(:|\/|$)/i.test(text)
  let url: URL
  try {
    url = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(text) ? text : `${plain ? 'http' : 'https'}://${text}`)
  } catch {
    return { ok: false, why: 'That does not look like an address.' }
  }
  if (url.username || url.password) return { ok: false, why: 'Leave the name and the password out of the address.' }
  if (url.protocol === 'https:' || (url.protocol === 'http:' && HERE.has(url.hostname))) return { ok: true, base: url.origin }
  return { ok: false, why: 'The address has to begin with https://, so that nobody on the way can read along.' }
}
