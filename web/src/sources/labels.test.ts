import { describe, expect, it } from 'vitest'

import { formatCost, formatSpend } from './labels'

const SPEND = {
  calls: 12,
  input_tokens: 0,
  output_tokens: 0,
  cache_read_tokens: 0,
  cache_write_tokens: 0,
  audio_ms: 0,
  cost_usd: 0.4239,
  unpriced_calls: 0,
}

describe('cost of a run', () => {
  it('shows dollars and cents, and never a false zero', () => {
    expect(formatCost(0)).toBe('$0.00')
    expect(formatCost(0.004)).toBe('under $0.01')
    expect(formatCost(1.236)).toBe('$1.24')
  })

  it('gives the cost with the number of calls', () => {
    expect(formatSpend(SPEND)).toBe('$0.42 · 12 calls')
    expect(formatSpend({ ...SPEND, calls: 1 })).toBe('$0.42 · 1 call')
  })

  it('says when some calls have no price set', () => {
    expect(formatSpend({ ...SPEND, unpriced_calls: 2 })).toBe('$0.42 · 12 calls, 2 with no price set')
  })
})
