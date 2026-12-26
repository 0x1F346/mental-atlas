import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'

import LjosSection from './LjosSection'

test('one framework at a time, none to begin with, and choosing one says which', () => {
  const onChoose = vi.fn()
  render(<LjosSection chosen="none" onChoose={onChoose} />)
  const choices = screen.getAllByRole('radio')
  expect(choices).toHaveLength(6)
  expect(screen.getByRole('radio', { name: /^None/ })).toBeChecked()
  fireEvent.click(screen.getByRole('radio', { name: /^Inner parts/ }))
  expect(onChoose).toHaveBeenCalledExactlyOnceWith('ifs')
})

test('nothing can be chosen before the settings are known', () => {
  render(<LjosSection chosen={null} onChoose={() => {}} />)
  for (const choice of screen.getAllByRole('radio')) expect(choice).toBeDisabled()
})
