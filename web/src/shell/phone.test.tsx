import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { expect, test, vi } from 'vitest'

import type { Home } from '../api/client'
import { goBack } from '../native/back'
import { type AppRecording, RecordingContext } from '../recording/context'
import TabBar from './TabBar'

vi.mock('../auth', () => ({ useAuth: () => ({ me: { name: 'Robin' }, signOut: vi.fn() }) }))

const Where = () => <output>{useLocation().pathname}</output>

function tabs({ at = '/atlas', waiting = 0, met = true } = {}) {
  const calls = { onAdd: vi.fn(), onTalk: vi.fn(), toAtlas: vi.fn() }
  render(
    <RecordingContext value={{ stage: 'idle' } as AppRecording}>
      <MemoryRouter initialEntries={[at]}>
        <TabBar
          home={{ ljos: { met, state: 'listening', glow: 0.3 } } as unknown as Home}
          today={[{ to: '/check-in', label: 'How are you today?', says: 'Half a minute' }]}
          waiting={waiting}
          adding={false}
          {...calls}
        />
        <Where />
      </MemoryRouter>
    </RecordingContext>,
  )
  return calls
}

test('the tab of what is open is marked, and the atlas is a page to come back to', () => {
  const { toAtlas } = tabs({ at: '/practices' })
  expect(screen.getByRole('button', { name: 'More' })).toHaveAttribute('data-here')
  const atlas = screen.getByRole('link', { name: 'Atlas' })
  expect(atlas).not.toHaveAttribute('aria-current')
  fireEvent.click(atlas)
  expect(toAtlas).toHaveBeenCalledOnce()
})

test('today says in words what waits, and never how much of it on the tab', () => {
  tabs({ waiting: 3 })
  const tab = screen.getByRole('button', { name: 'Today, something waits for you in Review' })
  expect(tab).toHaveTextContent(/^Today$/)
  fireEvent.click(tab)
  const sheet = screen.getByRole('dialog', { name: 'Today' })
  expect(within(sheet).getByRole('link', { name: /Review.*3 sources/ })).toHaveAttribute('href', '/review')
  fireEvent.click(within(sheet).getByRole('link', { name: /How are you today/ }))
  expect(screen.getByRole('status')).toHaveTextContent('/check-in')
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('Ljós is in the middle, and says hello until he has been met', () => {
  const { onTalk } = tabs({ met: false })
  const ljos = screen.getByRole('button', { name: 'Meet Ljós' })
  expect(ljos).toHaveTextContent('Hello there')
  fireEvent.click(ljos)
  expect(onTalk).toHaveBeenCalledOnce()
})

test('the way back of an Android phone shuts a sheet, and then has nothing left to do', () => {
  tabs()
  expect(goBack()).toBe(false)
  fireEvent.click(screen.getByRole('button', { name: 'More' }))
  expect(screen.getByRole('dialog', { name: 'Robin' })).toBeInTheDocument()
  act(() => void expect(goBack()).toBe(true))
  expect(screen.queryByRole('dialog')).toBeNull()
})
