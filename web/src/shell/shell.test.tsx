import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

afterEach(() => vi.useRealTimers())

import { type AppRecording, RecordingContext } from '../recording/context'
import AddMenu, { WAYS } from './AddMenu'
import Hint from './Hint'
import NavMenu from './NavMenu'
import Over from './Over'
import PersonMenu from './PersonMenu'

vi.mock('../auth', () => ({ useAuth: () => ({ me: null, signOut: vi.fn() }) }))

function add() {
  const onClose = vi.fn()
  render(
    <MemoryRouter>
      <AddMenu onClose={onClose} />
    </MemoryRouter>,
  )
  return onClose
}

test('adding to the atlas offers six ways, each with a few words, and medication is not one', () => {
  add()
  const sheet = screen.getByRole('dialog', { name: 'Add to your atlas' })
  expect(sheet).toHaveAttribute('aria-modal', 'true')
  const ways = within(sheet).getAllByRole('link')
  expect(ways.map((way) => way.getAttribute('href'))).toEqual([
    '/check-in',
    '/journal',
    '/record',
    '/therapy',
    '/signals',
    '/sources',
  ])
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
  fireEvent.pointerEnter(journal, { pointerType: 'mouse' })
  expect(says()).toHaveTextContent('Write, speak, or add a photo or file.')
  fireEvent.pointerLeave(journal, { pointerType: 'mouse' })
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

function over(inside = <p>A page</p>) {
  vi.useFakeTimers()
  const onClose = vi.fn()
  const { container } = render(<Over onClose={onClose}>{inside}</Over>)
  return { onClose, page: container.querySelector('.over') as HTMLElement }
}

test('a page over the atlas is put away by its cross, after it has eased out', () => {
  const { onClose, page } = over()
  fireEvent.click(screen.getByRole('button', { name: 'Return to your atlas' }))
  expect(page).toHaveClass('leaving')
  expect(onClose).not.toHaveBeenCalled()
  // A second press while it leaves does nothing more.
  fireEvent.click(screen.getByRole('button', { name: 'Return to your atlas' }))
  vi.advanceTimersByTime(200)
  expect(onClose).toHaveBeenCalledTimes(1)
})

test('Escape and a press on the dimmed atlas beside the page put it away too', () => {
  const first = over()
  fireEvent.keyDown(document.body, { key: 'Escape' })
  vi.advanceTimersByTime(200)
  expect(first.onClose).toHaveBeenCalledTimes(1)
  cleanup()
  const second = over()
  // A press inside the page is not a press beside it.
  fireEvent.mouseDown(screen.getByText('A page'))
  vi.advanceTimersByTime(200)
  expect(second.onClose).not.toHaveBeenCalled()
  fireEvent.mouseDown(second.page)
  vi.advanceTimersByTime(200)
  expect(second.onClose).toHaveBeenCalledTimes(1)
})

test('Escape leaves a page alone while words are being written on it', () => {
  const { onClose } = over(
    <>
      <label>
        A few words
        <textarea defaultValue="" />
      </label>
      <button type="button">Somewhere else</button>
    </>,
  )
  const box = screen.getByLabelText('A few words')
  // In the box, Escape is the box's.
  fireEvent.keyDown(box, { key: 'Escape' })
  // Out of the box, with words in it, they are not thrown away by one key.
  fireEvent.change(box, { target: { value: 'An invented thought' } })
  fireEvent.keyDown(screen.getByRole('button', { name: 'Somewhere else' }), { key: 'Escape' })
  vi.advanceTimersByTime(200)
  expect(onClose).not.toHaveBeenCalled()
  // The cross still works: it is pressed on purpose.
  fireEvent.click(screen.getByRole('button', { name: 'Return to your atlas' }))
  vi.advanceTimersByTime(200)
  expect(onClose).toHaveBeenCalledTimes(1)
})

test('the menu under the rune of the owner lists what is about them and the app, in order', () => {
  render(
    <MemoryRouter>
      <RecordingContext value={{ stage: 'idle' } as AppRecording}>
        <PersonMenu />
      </RecordingContext>
    </MemoryRouter>,
  )
  const button = screen.getByRole('button', { name: 'You' })
  expect(screen.queryByRole('list')).toBeNull()
  fireEvent.click(button)
  expect(screen.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
    'Profile',
    'Settings',
    'Language',
    'About',
    'Log out',
  ])
  fireEvent.keyDown(document.body, { key: 'Escape' })
  expect(screen.queryByRole('list')).toBeNull()
})
