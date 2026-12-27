import { expect, test } from 'vitest'

import { readAddress } from './address'

test('an address may be typed the short way, and only its place is kept', () => {
  expect(readAddress(' my-computer.example.ts.net ')).toEqual({ ok: true, base: 'https://my-computer.example.ts.net' })
  expect(readAddress('https://atlas.example:8443/settings?x=1')).toEqual({ ok: true, base: 'https://atlas.example:8443' })
})

test('an unsafe address is only taken for this device itself', () => {
  expect(readAddress('localhost:8000')).toEqual({ ok: true, base: 'http://localhost:8000' })
  expect(readAddress('http://127.0.0.1:8000/')).toEqual({ ok: true, base: 'http://127.0.0.1:8000' })
  for (const typed of [
    'http://192.168.1.20:8000',
    'http://atlas.example',
    'http://localhost.example.com',
    'javascript:alert(1)',
    'file:///etc/hosts',
    'ftp://localhost',
  ])
    expect(readAddress(typed)).toMatchObject({ ok: false })
})

test('what is not an address, or holds a password, says what is wrong', () => {
  expect(readAddress('  ')).toEqual({ ok: false, why: 'Write the address of your atlas.' })
  expect(readAddress('not an address')).toEqual({ ok: false, why: 'That does not look like an address.' })
  expect(readAddress('https://me:secret@atlas.example')).toEqual({
    ok: false,
    why: 'Leave the name and the password out of the address.',
  })
})
