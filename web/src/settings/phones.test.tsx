import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'

import { api } from '../api/client'
import PhonesSection from './PhonesSection'

vi.mock('../auth', () => ({ useAuth: () => ({ signOut: vi.fn() }) }))

let devices: { id: string; device: string; added_at: string; this_one: boolean }[] = []
beforeEach(() => {
  devices = [{ id: 'one', device: 'iPhone', added_at: '2026-12-01T10:00:00Z', this_one: false }]
  vi.spyOn(api, 'GET').mockImplementation((async () => ({ data: devices, response: new Response() })) as never)
})

test('a lost phone is signed out from the computer', async () => {
  const end = vi.spyOn(api, 'DELETE').mockImplementation((async () => {
    devices = []
    return { response: new Response(null, { status: 204 }) }
  }) as never)
  render(<PhonesSection />)
  fireEvent.click(await screen.findByRole('button', { name: 'Sign out iPhone' }))
  await waitFor(() => expect(screen.getByText('No phone is signed in.')).toBeInTheDocument())
  expect(end).toHaveBeenCalledWith('/api/v1/auth/devices/{device_id}', { params: { path: { device_id: 'one' } } })
  // How this device locks is asked on a phone only.
  expect(screen.queryByRole('checkbox')).toBeNull()
})
