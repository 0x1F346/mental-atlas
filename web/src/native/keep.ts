// What the app keeps on the phone, in the phone's own safe (the Keychain on an iPhone, the
// Keystore on Android): where the atlas is, the sign-in, and how the app is locked. Nothing
// from the atlas itself is ever kept here (D-181).
import { SecureStorage, KeychainAccess } from '@aparajita/capacitor-secure-storage'

import { inApp } from './app'

export interface Kept {
  address: string | null
  token: string | null
  /** Ask for the face, the finger or the phone's code before anything is shown. */
  lock: boolean
  /** Cover the app where the phone shows all open apps. */
  cover: boolean
}

const NOTHING: Kept = { address: null, token: null, lock: true, cover: true }
let kept: Kept = NOTHING

/** What is kept, as read when the app began and changed since. */
export const keeping = (): Readonly<Kept> => kept

export async function readKept(): Promise<void> {
  if (!inApp) return
  await SecureStorage.setKeyPrefix('atlas_')
  // Only while the phone is unlocked, and never carried to another phone by a backup.
  await SecureStorage.setDefaultKeychainAccess(KeychainAccess.whenUnlockedThisDeviceOnly)
  const [address, token, lock, cover] = await Promise.all(
    (['address', 'token', 'lock', 'cover'] as const).map((key) => SecureStorage.get(key).catch(() => null)),
  )
  kept = {
    address: typeof address === 'string' ? address : null,
    token: typeof token === 'string' ? token : null,
    lock: lock !== false,
    cover: cover !== false,
  }
}

export async function keep(changes: Partial<Kept>): Promise<void> {
  kept = { ...kept, ...changes }
  if (!inApp) return
  for (const [key, value] of Object.entries(changes)) {
    if (value === null) await SecureStorage.remove(key)
    else await SecureStorage.set(key, value)
  }
}
