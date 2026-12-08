import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import UploadForm from './UploadForm'

afterEach(() => {
  vi.unstubAllGlobals()
})

function renderForm() {
  vi.stubGlobal(
    'fetch',
    // The model picker asks for its choices; without them it shows nothing.
    vi.fn(async () => new Response(JSON.stringify({ error: { code: 'x', message: 'x' } }), { status: 500, headers: { 'content-type': 'application/json' } })),
  )
  render(
    <MemoryRouter>
      <UploadForm />
    </MemoryRouter>,
  )
  return screen.getByRole('form', { name: 'Add a source' })
}

function drop(target: HTMLElement, file: File) {
  const dataTransfer = { files: [file], types: ['Files'] }
  fireEvent.dragEnter(target, { dataTransfer })
  expect(screen.getByText('Drop it to add it here')).toBeInTheDocument()
  fireEvent.drop(target, { dataTransfer })
}

test('a dropped recording is taken as the file, with its name as the title', async () => {
  const form = renderForm()
  drop(form, new File(['invented sound'], 'session 12.m4a', { type: 'audio/mp4' }))
  expect(await screen.findByRole('status')).toHaveTextContent('To be added: session 12.m4a')
  expect(screen.getByLabelText('Title')).toHaveValue('session 12')
  expect(screen.getByLabelText('Audio or video file')).not.toBeRequired()
  expect(screen.getByRole('radio', { name: 'Recording' })).toBeChecked()
})

test('a dropped text file fills in the text and keeps a title already given', async () => {
  const form = renderForm()
  fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'An invented title' } })
  drop(form, new File(['An invented page.'], 'page.txt', { type: 'text/plain' }))
  expect(await screen.findByRole('textbox', { name: 'Text' })).toHaveValue('An invented page.')
  expect(screen.getByRole('radio', { name: 'Text' })).toBeChecked()
  expect(screen.getByLabelText('Title')).toHaveValue('An invented title')
})

test('a dropped picture is sent to the journal in words', async () => {
  const form = renderForm()
  drop(form, new File(['an invented picture'], 'page.jpg', { type: 'image/jpeg' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('A picture of a page goes in the Journal')
})
