import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, test, vi } from 'vitest'

import AddMenu, { WAYS } from './AddMenu'
import Hint from './Hint'
import NavMenu from './NavMenu'

function add() {
  const onClose = vi.fn()
  render(
    <MemoryRouter>
      <AddMenu onClose={onClose} />
    </MemoryRouter>,
  )
  return onClose
}

test('adding to the atlas offers five ways, each with a few words, and medication is not one', () => {
  add()
  const sheet = screen.getByRole('dialog', { name: 'Add to your atlas' })
  expect(sheet).toHaveAttribute('aria-modal', 'true')
  const ways = within(sheet).getAllByRole('link')
  expect(ways.map((way) => way.getAttribute('href'))).toEqual(['/check-in', '/journal', '/therapy', '/signals', '/sources'])
  for (const way of WAYS) {
    const link = within(sheet).getByRole('link', { name: new RegExp(`^${way.name}`) })
    expect(link).toHaveTextContent(way.short)
  }
  expect(sheet).not.toHaveTextContent(/medication/i)
})

test('Ljós asks what to add, and says what a way is while it is pointed at', () => {
  add()
  const says = () => document.querySelector('.add-says')
  expect(says()).toHaveTextContent('What would you like to add?')
  const journal = screen.getByRole('link', { name: /^Journal/ })
  fireEvent.mouseEnter(journal)
  expect(says()).toHaveTextContent('Write, speak, or photograph a page.')
  fireEvent.mouseLeave(journal)
  expect(says()).toHaveTextContent('What would you like to add?')
  // The same by keyboard.
  fireEvent.focus(screen.getByRole('link', { name: /^Check-in/ }))
  expect(says()).toHaveTextContent('A minute to say how you are')
})

test('the sheet closes on Escape, on its button, on the dimmed sky and when a way is chosen', () => {
  const onClose = add()
  fireEvent.keyDown(document.body, { key: 'Escape' })
  fireEvent.click(screen.getByRole('button', { name: 'Close' }))
  fireEvent.click(document.querySelector('.add-veil') as Element)
  fireEvent.click(screen.getByRole('link', { name: /^Sources/ }))
  expect(onClose).toHaveBeenCalledTimes(4)
  // A press inside the sheet is not a press on the sky behind it.
  fireEvent.click(screen.getByRole('dialog'))
  expect(onClose).toHaveBeenCalledTimes(4)
})

test('the keyboard starts on the sheet, and Tab stays in it', () => {
  add()
  const sheet = screen.getByRole('dialog')
  const first = screen.getByRole('link', { name: /^Check-in/ })
  const close = screen.getByRole('button', { name: 'Close' })
  // Nothing is chosen for the owner: Ljós's question stands until they move.
  expect(sheet).toHaveFocus()
  expect(document.querySelector('.add-says')).toHaveTextContent('What would you like to add?')
  close.focus()
  fireEvent.keyDown(close, { key: 'Tab' })
  expect(first).toHaveFocus()
  fireEvent.keyDown(first, { key: 'Tab', shiftKey: true })
  expect(close).toHaveFocus()
})

test('a menu in the top bar lists its places with what each is, and closes again', () => {
  render(
    <MemoryRouter initialEntries={['/reviews']}>
      <NavMenu
        label="Understand"
        links={[
          { to: '/atlas/timeline', label: 'Timeline', says: 'Side by side' },
          { to: '/reviews', label: 'Looking back', says: 'A week or a month' },
        ]}
      />
    </MemoryRouter>,
  )
  const button = screen.getByRole('button', { name: 'Understand' })
  // It is lit while one of its places is open.
  expect(button).toHaveAttribute('data-here')
  expect(screen.queryByRole('link')).toBeNull()
  fireEvent.click(button)
  expect(button).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByRole('link', { name: /Timeline/ })).toHaveTextContent('Side by side')
  expect(screen.getByRole('link', { name: /Looking back/ })).toHaveAttribute('aria-current', 'page')
  fireEvent.keyDown(document.body, { key: 'Escape' })
  expect(screen.queryByRole('link')).toBeNull()
  fireEvent.click(button)
  fireEvent.pointerDown(document.body)
  expect(screen.queryByRole('link')).toBeNull()
  fireEvent.click(button)
  fireEvent.click(screen.getByRole('link', { name: /Timeline/ }))
  expect(screen.queryByRole('link')).toBeNull()
})

test('a hint describes the words it is on, for a pointer and for the keyboard', () => {
  render(<Hint says="What a type is.">Type</Hint>)
  const tip = screen.getByRole('tooltip', { hidden: true })
  expect(tip).toHaveTextContent('What a type is.')
  expect(tip.parentElement).toHaveAttribute('aria-describedby', tip.id)
  expect(tip.parentElement).toHaveAttribute('tabindex', '0')
})
