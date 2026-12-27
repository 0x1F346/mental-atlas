import { useState } from 'react'

/** One change at a time, with what went wrong said in words. */
export function useSaving() {
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true)
    setError(null)
    try {
      await action()
      return true
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not save.')
      return false
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, setError, run }
}
