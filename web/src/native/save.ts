// Giving the owner a file. A browser downloads it. A phone has no such place, so the app
// offers it to the phone's own sheet for saving and sharing, and then lets its copy go.
import { inApp, platform } from './app'

// Long enough for whoever was handed a file to have read it.
const READING_MS = 120_000

/** Lets go of every copy made for sharing. Also done when the app opens, in case it was shut before. */
export async function sweepShared(): Promise<void> {
  const { Filesystem, Directory } = await import('@capacitor/filesystem')
  await Filesystem.rmdir({ path: 'to-share', directory: Directory.Cache, recursive: true }).catch(() => undefined)
}

async function offer(name: string, write: (path: string) => Promise<string>) {
  const [{ Filesystem, Directory }, { Share }] = await Promise.all([import('@capacitor/filesystem'), import('@capacitor/share')])
  const path = `to-share/${name}`
  try {
    await Filesystem.mkdir({ path: 'to-share', directory: Directory.Cache, recursive: true }).catch(() => undefined)
    const uri = await write(path)
    // Put away without choosing is not a failure.
    await Share.share({ files: [uri], dialogTitle: name }).catch((reason: unknown) => {
      if (!/cancel/i.test(String((reason as Error | null)?.message))) throw reason
    })
  } finally {
    // An iPhone says when the file has arrived. Android only says who it was handed to.
    if (platform === 'android') setTimeout(() => void sweepShared(), READING_MS)
    else await sweepShared()
  }
}

/** Something written here, such as a report. */
export async function saveText(name: string, text: string, type: string): Promise<void> {
  if (inApp) {
    const { Filesystem, Directory, Encoding } = await import('@capacitor/filesystem')
    return offer(name, async (path) => {
      const { uri } = await Filesystem.writeFile({ path, data: text, directory: Directory.Cache, encoding: Encoding.UTF8, recursive: true })
      return uri
    })
  }
  const url = URL.createObjectURL(new Blob([text], { type }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  URL.revokeObjectURL(url)
}

/** A file that is at an address, such as an export. */
export async function saveFrom(name: string, url: string): Promise<void> {
  if (!inApp) {
    window.open(url, '_self')
    return
  }
  const [{ Filesystem, Directory }, { FileTransfer }] = await Promise.all([
    import('@capacitor/filesystem'),
    import('@capacitor/file-transfer'),
  ])
  await offer(name, async (path) => {
    const { uri } = await Filesystem.getUri({ path, directory: Directory.Cache })
    await FileTransfer.downloadFile({ url, path: uri })
    return uri
  })
}
