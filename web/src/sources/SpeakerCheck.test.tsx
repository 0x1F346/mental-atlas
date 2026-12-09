import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Source, Speaker } from '../api/client'
import SpeakerCheck from './SpeakerCheck'

const SOURCE = {
  id: 's1',
  kind: 'therapy_session',
  title: 'Invented session',
  status: 'needs_speaker_check',
  audio_media_id: null,
} as unknown as Source

function voices(count: number): Speaker[] {
  return Array.from({ length: count }, (_, index) => ({
    id: `v${index + 1}`,
    role: null,
    first_start_ms: 0,
  })) as unknown as Speaker[]
}

afterEach(() => vi.unstubAllGlobals())

function stubFetch() {
  const bodies: { roles: Record<string, string> }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request) => {
      bodies.push(await input.clone().json())
      return new Response(JSON.stringify(SOURCE), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      })
    }),
  )
  return bodies
}

describe('the voice check', () => {
  it('with two voices asks only which one is the owner', async () => {
    const bodies = stubFetch()
    const onDone = vi.fn()
    render(<SpeakerCheck source={SOURCE} speakers={voices(2)} required onDone={onDone} />)
    expect(screen.queryByText('Which voice is your therapist?')).toBeNull()
    fireEvent.click(screen.getByLabelText('Voice 2 is me'))
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await waitFor(() => expect(onDone).toHaveBeenCalled())
    expect(bodies[0]?.roles).toEqual({ v2: 'self', v1: 'therapist' })
  })

  it('with a third voice also asks which one is the therapist', async () => {
    const bodies = stubFetch()
    const onDone = vi.fn()
    render(<SpeakerCheck source={SOURCE} speakers={voices(3)} required onDone={onDone} />)
    const go = screen.getByRole('button', { name: 'Continue' }) as HTMLButtonElement
    fireEvent.click(screen.getByLabelText('Voice 2 is me'))
    // Naming the owner is not enough: the therapist is one of the other two, or neither.
    expect(go.disabled).toBe(true)
    expect((screen.getByLabelText('Voice 2 is my therapist') as HTMLInputElement).disabled).toBe(true)
    fireEvent.click(screen.getByLabelText('Voice 3 is my therapist'))
    expect(go.disabled).toBe(false)
    fireEvent.click(go)
    await waitFor(() => expect(onDone).toHaveBeenCalled())
    expect(bodies[0]?.roles).toEqual({ v2: 'self', v1: 'other', v3: 'therapist' })
  })

  it('lets a three-voice recording have no therapist in it', async () => {
    const bodies = stubFetch()
    const onDone = vi.fn()
    render(<SpeakerCheck source={SOURCE} speakers={voices(3)} required onDone={onDone} />)
    fireEvent.click(screen.getByLabelText('Voice 1 is me'))
    fireEvent.click(screen.getByLabelText('None of them'))
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await waitFor(() => expect(onDone).toHaveBeenCalled())
    expect(bodies[0]?.roles).toEqual({ v1: 'self', v2: 'other', v3: 'other' })
  })
})
