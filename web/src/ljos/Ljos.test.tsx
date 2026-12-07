import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'

import css from '../index.css?raw'
import Ljos, { type LjosState } from './Ljos'

const STATES: LjosState[] = ['listening', 'curious', 'playful', 'quiet']

test.each(STATES)('draws Ljós %s, with the state in his accessible name', (state) => {
  render(<Ljos state={state} />)
  const ljos = screen.getByRole('img', { name: `Ljós, ${state}` })
  expect(ljos).toHaveAttribute('data-state', state)
})

test('has a body, two ears, a five-pointed star and a glow', () => {
  render(<Ljos />)
  expect(screen.getByTestId('ljos-body')).toBeInTheDocument()
  expect(screen.getByTestId('ljos-ears').querySelectorAll('circle:not([stroke="none"])')).toHaveLength(2)
  // Five outer and five inner points.
  expect(screen.getByTestId('ljos-star').getAttribute('points')?.split(' ')).toHaveLength(10)
  expect(screen.getByTestId('ljos-glow')).toBeInTheDocument()
})

test('is listening by default and cannot take focus', () => {
  render(<Ljos />)
  const ljos = screen.getByRole('img', { name: 'Ljós, listening' })
  expect(ljos).toHaveAttribute('focusable', 'false')
  expect(ljos).not.toHaveAttribute('tabindex')
})

test('a brighter glow means a brighter star, within bounds', () => {
  const { unmount } = render(<Ljos glow={0} />)
  const dim = Number(screen.getByTestId('ljos-star').getAttribute('fill-opacity'))
  unmount()
  render(<Ljos glow={7} />)
  const bright = Number(screen.getByTestId('ljos-star').getAttribute('fill-opacity'))
  expect(dim).toBeLessThan(bright)
  expect(bright).toBeLessThanOrEqual(1)
})

test('is hidden from assistive technology when a control beside him names him', () => {
  const { container } = render(<Ljos decorative />)
  expect(screen.queryByRole('img')).toBeNull()
  expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
})

test('every state has its own motion, and all of it stops under reduced motion', () => {
  for (const state of STATES) expect(css).toContain(`.ljos[data-state='${state}']`)
  const reduced = css.slice(css.lastIndexOf('@media (prefers-reduced-motion: reduce)', css.indexOf('.ljos-corner')))
  expect(reduced).toMatch(/\.ljos \* \{\s*animation: none !important;/)
})
