import { api, fileUrl, unwrap } from '../api/client'

/** The longest edge worth sending: beyond it the reader sees no more detail. */
export const MAX_EDGE = 2576
/** What the reader accepts as it is. Anything else is redrawn as a JPEG, if the browser can. */
const READABLE = ['image/jpeg', 'image/png', 'image/webp', 'image/gif']

export function isImage(file: Blob): boolean {
  return file.type.startsWith('image/')
}

/**
 * Make a photograph small enough to send: a phone's picture is several times larger
 * than the reader can use. A picture this browser cannot redraw is sent as it is.
 */
export async function preparePage(file: Blob): Promise<Blob> {
  if (typeof createImageBitmap !== 'function') return file
  let picture: ImageBitmap
  try {
    picture = await createImageBitmap(file)
  } catch {
    return file
  }
  try {
    const scale = Math.min(1, MAX_EDGE / Math.max(picture.width, picture.height))
    if (scale === 1 && READABLE.includes(file.type)) return file
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(picture.width * scale)
    canvas.height = Math.round(picture.height * scale)
    const context = canvas.getContext('2d')
    if (!context) return file
    context.drawImage(picture, 0, 0, canvas.width, canvas.height)
    const drawn = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.9))
    return drawn ?? file
  } finally {
    picture.close()
  }
}

/**
 * Add a photographed page: start the entry, send the image straight to object storage,
 * then ask for it to be read. Returns the entry's id; the entry page follows the reading.
 */
export async function sendPage(file: Blob): Promise<string> {
  const image = await preparePage(file)
  const entry = unwrap(
    await api.POST('/api/v1/journal', { body: { way: 'page', body: '', content_type: image.type } }),
  )
  try {
    const upload = entry.upload
    if (!upload) throw new Error('The server did not return an upload link.')
    // The signed link belongs to object storage, not to the API, so it is not in the client.
    const put = await fetch(fileUrl(upload.url), { method: upload.method, headers: upload.headers, body: image })
    if (!put.ok) throw new Error('The upload failed.')
    unwrap(await api.POST('/api/v1/journal/{entry_id}/read', { params: { path: { entry_id: entry.id } } }))
  } catch (error) {
    // A page that did not arrive leaves no empty draft behind.
    await api.DELETE('/api/v1/journal/{entry_id}', { params: { path: { entry_id: entry.id } } }).catch(() => undefined)
    throw error
  }
  return entry.id
}
