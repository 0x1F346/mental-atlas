import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'

import { lensOf, type Framework } from './lens'

afterEach(cleanup)

const CBT: Framework = {
  key: 'cbt',
  name: 'Cognitive behavioural therapy',
  terms: [
    { node_type: 'belief', term: 'Thought or belief' },
    { node_type: 'feeling', term: 'Emotion' },
  ],
}

test('a lens gives a framework’s name for the kinds of concept it has one for, and none for the rest', () => {
  const lens = lensOf(CBT)
  expect(lens?.name).toBe('Cognitive behavioural therapy')
  expect(lens?.terms.belief).toBe('Thought or belief')
  expect(lens?.terms.person).toBeUndefined()
  expect(lensOf(undefined)).toBeNull()
})

// The row on the map itself is exercised in map.test.tsx and in the browser test.
test('a chip built with a lens keeps the plain name first', () => {
  const lens = lensOf(CBT)
  render(
    <button type="button">
      Belief
      {lens?.terms.belief && <span> · {lens.terms.belief}</span>}
    </button>,
  )
  const chip = screen.getByRole('button')
  expect(chip.textContent).toBe('Belief · Thought or belief')
  fireEvent.click(chip)
  expect(within(chip).getByText(/Thought or belief/)).toBeTruthy()
})
