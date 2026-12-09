import { expect, test } from 'vitest'

import { target } from '../e2e/target'

test('the browser tests refuse to run without a scratch stack', () => {
  expect(() => target({})).toThrow(/scratch stack/)
  expect(() => target({ E2E_BASE_URL: '' })).toThrow(/scratch stack/)
})

test('they run against the scratch stack they are given', () => {
  expect(target({ E2E_BASE_URL: 'http://localhost:5183' })).toBe('http://localhost:5183')
})
