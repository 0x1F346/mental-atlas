import { afterEach, expect, test } from 'vitest'

import { NO_TEXTURE, texture, tryingTexture } from './texture'

afterEach(() => window.history.pushState(null, '', '/'))

test('the sky has no texture unless the owner moves a slider', () => {
  expect(texture).toEqual(NO_TEXTURE)
  expect(NO_TEXTURE).toMatchObject({ grain: 0, speed: 0, steps: 0, chunk: 1 })
})

test('the sliders are only there when the page is opened for them', () => {
  expect(tryingTexture()).toBe(false)
  window.history.pushState(null, '', '/atlas?textures')
  expect(tryingTexture()).toBe(true)
  window.history.pushState(null, '', '/atlas?texture')
  expect(tryingTexture()).toBe(true)
})
