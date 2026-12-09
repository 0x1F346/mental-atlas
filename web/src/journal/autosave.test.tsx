import { act, render } from '@testing-library/react'
import { useLayoutEffect } from 'react'
import { afterEach, expect, test, vi } from 'vitest'

import { SAVE_DELAY_MS, useAutosave } from './useAutosave'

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
