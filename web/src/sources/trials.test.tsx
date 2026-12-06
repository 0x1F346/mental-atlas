import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

import TrialsPage, { describeModels } from './TrialsPage'

const MODELS = {
  speakers: 'claude-haiku-5-5',
  statements: 'claude-sonnet-5-5',
  concepts: 'claude-sonnet-5-5',
  match: 'claude-haiku-5-5',
  statements_effort: 'medium',
  concepts_effort: 'medium',
}
const SPEND = {
  calls: 4, input_tokens: 1000, output_tokens: 500, cache_read_tokens: 0, cache_write_tokens: 0,
  audio_ms: 0, cost_usd: 0.12, unpriced_calls: 0,
} // prettier-ignore

function trial(id: string, more: Record<string, unknown> = {}) {
  return {
    id, source_id: 's1', label: null, status: 'succeeded', error: null, models: MODELS,
    created_at: '2026-12-06T10:00:00Z', started_at: null, finished_at: null,
    stages: [{ stage: 'statements', status: 'succeeded', error: null, model: MODELS.statements, effort: 'medium', duration_ms: 4000, spend: SPEND }],
    spend: SPEND,
    counts: {
      statements: 12, statements_by_kind: {}, concepts: 9, concepts_by_type: {}, new_concepts: 7,
      matched_concepts: 2, relationships: 5, dropped: { quote_not_found: 1 },
    },
    ...more,
  } // prettier-ignore
}

const CHOICES = { models: ['claude-sonnet-5-5', 'claude-opus-5-5'], efforts: ['medium', 'high'], defaults: MODELS, prices: {} }
const OPUS = { ...MODELS, concepts: 'claude-opus-5-5', concepts_effort: 'high' }

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

/** A small stand-in for the API: it keeps a list of trials and records what was sent. */
function stubApi(trials: ReturnType<typeof trial>[]) {
  const sent: { url: string; method: string; body: unknown }[] = []
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request) => {
      const url = new URL(input.url)
      const text = await input.clone().text()
      const body: unknown = text ? JSON.parse(text) : null
      sent.push({ url: url.pathname + url.search, method: input.method, body })
      if (url.pathname.endsWith('/model-choices')) return json(CHOICES)
      if (url.pathname.endsWith('/trials/estimate')) return json({ cost_usd: 0.4, unpriced_models: [] })
      if (url.pathname.endsWith('/trials/compare')) {
        return json({
          first: trials[0],
          second: trials[1],
          statements: { both: 10, only_first: [{ kind: 'feeling', text: 'An invented statement', quote: 'invented' }], only_second: [] },
          concepts: { both: 8, only_first: [], only_second: [{ type: 'feeling', name: 'Invented dread', description: null, is_new: true }] },
        })
      }
      if (url.pathname.endsWith('/promote')) return json({ id: 's1' })
      if (input.method === 'POST') {
        trials.push(trial('t-new', { status: 'queued', label: (body as { label: string }).label }))
        return json(trials[trials.length - 1], 201)
      }
      if (input.method === 'DELETE') return new Response(null, { status: 204 })
      return json(trials)
    }),
  )
  return sent
}

function open() {
  return render(
    <MemoryRouter initialEntries={['/sources/s1/trials']}>
      <Routes>
        <Route path="/sources/:sourceId/trials" element={<TrialsPage />} />
        <Route path="/sources/:sourceId" element={<p>The source page</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('comparing models on one source', () => {
  it('names the models of a trial', () => {
    expect(describeModels(OPUS)).toBe('Sonnet 5.5 (medium) for statements · Opus 5.5 (high) for concepts')
  })

  it('shows an estimate and starts a trial with the models picked', async () => {
    const sent = stubApi([])
    open()
    await screen.findByText(/About \$0\.40/)
    fireEvent.change(await screen.findByLabelText('Finding concepts and linking them to your atlas'), {
      target: { value: 'claude-opus-5-5' },
    })
    fireEvent.change(screen.getByLabelText('Name (optional)'), { target: { value: 'Opus for concepts' } })
    fireEvent.click(screen.getByRole('button', { name: 'Start trial' }))
    await waitFor(() =>
      expect(sent.find((call) => call.method === 'POST' && call.url.endsWith('/trials'))?.body).toEqual({
        models: { concepts: 'claude-opus-5-5' },
        label: 'Opus for concepts',
      }),
    )
    expect(await screen.findByText('Opus for concepts')).toBeTruthy()
    expect(screen.getByText('Waiting')).toBeTruthy()
  })

  it('compares two trials and lists what only one of them found', async () => {
    const sent = stubApi([trial('t1'), trial('t2', { models: OPUS, label: 'Opus' })])
    open()
    const boxes = await screen.findAllByRole('checkbox')
    expect(screen.getAllByText(/12 statements · 9 concepts \(7 new, 2 already in your atlas\)/)).toHaveLength(2)
    fireEvent.click(boxes[0] as HTMLElement)
    fireEvent.click(boxes[1] as HTMLElement)
    expect(await screen.findByText('Statements: 10 found by both')).toBeTruthy()
    expect(sent.some((call) => call.url.includes('/trials/compare?first=t1&second=t2'))).toBe(true)
    expect(screen.getByText('An invented statement')).toBeTruthy()
    expect(screen.getByText('Invented dread')).toBeTruthy()
    expect(screen.getByText('Only Opus (1)')).toBeTruthy()
    expect(screen.getByRole('row', { name: /Cost \$0\.12 \$0\.12/ })).toBeTruthy()
  })

  it('uses a trial as the result after asking, and goes back to the source', async () => {
    const sent = stubApi([trial('t1')])
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    open()
    fireEvent.click(await screen.findByRole('button', { name: 'Use this result' }))
    expect(await screen.findByText('The source page')).toBeTruthy()
    expect(sent.some((call) => call.method === 'POST' && call.url.endsWith('/trials/t1/promote'))).toBe(true)
  })
})
