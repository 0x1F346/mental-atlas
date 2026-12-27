import { afterEach, beforeEach, expect, test, vi } from 'vitest'

const here = vi.hoisted(() => ({ inApp: true, platform: 'ios' }))
vi.mock('./app', () => here)

const rmdir = vi.fn(async () => undefined)
const share = vi.fn(async () => ({}))
vi.mock('@capacitor/filesystem', () => ({
  Directory: { Cache: 'CACHE' },
  Encoding: { UTF8: 'utf8' },
  Filesystem: { mkdir: async () => undefined, rmdir, writeFile: async ({ path }: { path: string }) => ({ uri: `file:///${path}` }) },
}))
vi.mock('@capacitor/share', () => ({ Share: { share } }))

import { saveText } from './save'

beforeEach(() => {
  vi.useFakeTimers()
  rmdir.mockClear()
  share.mockReset().mockResolvedValue({})
})
afterEach(() => vi.useRealTimers())

test('an iPhone lets its copy go as soon as it was shared', async () => {
  here.platform = 'ios'
  await saveText('report.md', 'invented', 'text/markdown')
  expect(share).toHaveBeenCalledWith({ files: ['file:///to-share/report.md'], dialogTitle: 'report.md' })
  expect(rmdir).toHaveBeenCalledOnce()
})

test('on Android whoever was handed the file has time to read it', async () => {
  here.platform = 'android'
  await saveText('report.md', 'invented', 'text/markdown')
  expect(rmdir).not.toHaveBeenCalled()
  await vi.advanceTimersByTimeAsync(121_000)
  expect(rmdir).toHaveBeenCalledOnce()
})

test('putting the sheet away is not a failure, and anything else is', async () => {
  here.platform = 'ios'
  share.mockRejectedValueOnce(new Error('Share canceled'))
  await expect(saveText('report.md', 'invented', 'text/markdown')).resolves.toBeUndefined()
  share.mockRejectedValueOnce(new Error('No room'))
  await expect(saveText('report.md', 'invented', 'text/markdown')).rejects.toThrow('No room')
  expect(rmdir).toHaveBeenCalledTimes(2)
})
