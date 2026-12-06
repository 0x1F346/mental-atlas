import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import ModelPicker from './ModelPicker'
import { modelName, overrides } from './models'

const CHOICES = {
  models: ['claude-haiku-5-5', 'claude-sonnet-5-5', 'claude-opus-5-5'],
  efforts: ['low', 'medium', 'high'],
  defaults: {
    speakers: 'claude-haiku-5-5',
    statements: 'claude-sonnet-5-5',
    concepts: 'claude-sonnet-5-5',
    match: 'claude-haiku-5-5',
    statements_effort: 'medium',
    concepts_effort: 'medium',
  },
  prices: { 'claude-opus-5-5': { input: 4, output: 20 } },
}

afterEach(() => vi.unstubAllGlobals())

function stubChoices() {
  vi.stubGlobal(
    'fetch',
    vi.fn(
      async () =>
        new Response(JSON.stringify(CHOICES), { status: 200, headers: { 'content-type': 'application/json' } }),
    ),
  )
}

describe('choosing models for a run', () => {
  it('reads a model id as a name', () => {
    expect(modelName('claude-opus-5-5')).toBe('Opus 5.5')
    expect(modelName('claude-haiku-5-5')).toBe('Haiku 5.5')
    expect(modelName('jev-latest')).toBe('Jev Latest')
  })

  it('keeps only what differs from the defaults', () => {
    const models = { ...CHOICES.defaults, concepts: 'claude-opus-5-5', concepts_effort: 'high' }
    expect(overrides(models, CHOICES.defaults)).toEqual({ concepts: 'claude-opus-5-5', concepts_effort: 'high' })
  })

  it('names the default in each list and reports a pick, then its removal', async () => {
    stubChoices()
    const changes: Record<string, string>[] = []
    const { rerender } = render(<ModelPicker value={{}} onChange={(next) => changes.push(next)} open />)
    const concepts = (await screen.findByLabelText(
      'Finding concepts and linking them to your atlas',
    )) as HTMLSelectElement
    expect(concepts.options[0]?.textContent).toBe('Default (Sonnet 5.5)')
    expect(screen.getByLabelText('Effort for concepts')).toBeTruthy()
    expect(Array.from(concepts.options).some((o) => o.textContent?.includes('$4 in, $20 out'))).toBe(true)

    fireEvent.change(concepts, { target: { value: 'claude-opus-5-5' } })
    await waitFor(() => expect(changes).toEqual([{ concepts: 'claude-opus-5-5' }]))

    rerender(<ModelPicker value={{ concepts: 'claude-opus-5-5' }} onChange={(next) => changes.push(next)} open />)
    fireEvent.change(screen.getByLabelText('Finding concepts and linking them to your atlas'), {
      target: { value: '' },
    })
    await waitFor(() => expect(changes[1]).toEqual({}))
  })
})
