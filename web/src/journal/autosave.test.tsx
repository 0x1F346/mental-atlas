import { act, render } from '@testing-library/react'
import { useLayoutEffect } from 'react'
import { afterEach, expect, test, vi } from 'vitest'

import { RETRY_DELAY_MS, SAVE_DELAY_MS, useAutosave } from './useAutosave'

afterEach(() => {
  vi.useRealTimers()
})

/** Changes its value as soon as it is on the page, before any effect of the hook has run. */
function Early({ save }: { save: (value: string) => Promise<void> }) {
  const { state, change } = useAutosave<string>(save)
  useLayoutEffect(() => {
    change('typed at once')
  }, [change])
  return <p role="status">{state}</p>
}

test('a change made before the effects have run is still saved', async () => {
  vi.useFakeTimers()
  const save = vi.fn(async () => {})
  const { getByRole } = render(<Early save={save} />)
  expect(getByRole('status')).toHaveTextContent('waiting')
  await act(() => vi.advanceTimersByTimeAsync(SAVE_DELAY_MS))
  expect(save).toHaveBeenCalledExactlyOnceWith('typed at once')
  expect(getByRole('status')).toHaveTextContent('saved')
})

test('a save that fails as the editor closes is not tried again', async () => {
  vi.useFakeTimers()
  const save = vi.fn(async () => {
    throw new Error('refused')
  })
  const { unmount } = render(<Early save={save} />)
  // Closing sends what is unsaved, once.
  unmount()
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(save).toHaveBeenCalledTimes(1)
  await act(() => vi.advanceTimersByTimeAsync(RETRY_DELAY_MS * 3))
  expect(save).toHaveBeenCalledTimes(1)
})
