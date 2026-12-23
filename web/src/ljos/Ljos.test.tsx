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

test('is one picture, the owner’s, with a light behind it', () => {
  render(<Ljos size={90} />)
  const figure = screen.getByTestId('ljos-figure')
  expect(figure.tagName).toBe('IMG')
  expect(figure.getAttribute('src')).toMatch(/ljos.*\.png/)
  // The picture says nothing to a reader by itself: what holds it carries his name.
  expect(figure).toHaveAttribute('alt', '')
  expect(screen.getByTestId('ljos-glow')).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Ljós, listening' })).toHaveStyle({ width: '90px', height: '90px' })
})

test('is listening by default and cannot take focus', () => {
  render(<Ljos />)
  const ljos = screen.getByRole('img', { name: 'Ljós, listening' })
  expect(ljos).not.toHaveAttribute('tabindex')
})

test('a brighter glow means a brighter light, within bounds', () => {
  const lightOf = () => Number(screen.getByTestId('ljos-glow').style.getPropertyValue('--light'))
  const { unmount } = render(<Ljos glow={0} />)
  const dim = lightOf()
  unmount()
  render(<Ljos glow={7} />)
  const bright = lightOf()
  expect(dim).toBeLessThan(bright)
  expect(bright).toBeLessThanOrEqual(1)
})

test('is hidden from assistive technology when a control beside him names him', () => {
  const { container } = render(<Ljos decorative />)
  expect(screen.queryByRole('img')).toBeNull()
  expect(container.querySelector('.ljos')).toHaveAttribute('aria-hidden', 'true')
})

test('every state has its own motion, and all of it stops under reduced motion', () => {
  for (const state of STATES) expect(css).toContain(`.ljos[data-state='${state}']`)
  const reduced = css.slice(css.lastIndexOf('@media (prefers-reduced-motion: reduce)', css.indexOf('button.ljos-dock')))
  expect(reduced).toMatch(/\.ljos \* \{\s*animation: none !important;/)
})
