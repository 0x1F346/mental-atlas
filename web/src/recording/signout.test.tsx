import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import { type AppRecording, RecordingContext } from './context'
import SignOut from './SignOut'
import type { Stage } from './useRecording'

const signOut = vi.fn()
vi.mock('../auth', () => ({ useAuth: () => ({ signOut }) }))

afterEach(() => {
  signOut.mockClear()
  vi.restoreAllMocks()
})

function press(stage: Stage) {
  render(
    <RecordingContext value={{ stage } as AppRecording}>
      <SignOut />
    </RecordingContext>,
  )
  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
}

test('signing out with nothing to lose does not ask', () => {
  const asked = vi.spyOn(window, 'confirm')
  press('idle')
  expect(asked).not.toHaveBeenCalled()
  expect(signOut).toHaveBeenCalledOnce()
})

test.each(['recording', 'recorded', 'sending'] as const)('while it is %s, signing out asks first', (stage) => {
  const asked = vi.spyOn(window, 'confirm').mockReturnValue(false)
  press(stage)
  expect(asked).toHaveBeenCalledOnce()
  expect(signOut).not.toHaveBeenCalled()
})
