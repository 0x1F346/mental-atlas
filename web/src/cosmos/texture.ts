// Grain over the sky, and gas that is stepped or chunked. The owner tried them and did not
// want them, and asked to keep the dials: everything is off, and stays off until a slider is
// moved. The sliders are there when the page is opened with `?textures`, and nothing is kept.

export interface Texture {
  /** How strong the specks over the whole sky are. 0 is none. */
  grain: number
  /** How many screen pixels across one speck is. */
  size: number
  /** How many times a second the specks change. 0 holds them still, like paper. */
  speed: number
  /** How many steps of brightness the gas has, with speckle in between. 0 is smooth. */
  steps: number
  /** How many screen pixels across one block of gas is. 1 is as soft as it was. */
  chunk: number
}

export const NO_TEXTURE: Texture = { grain: 0, size: 1.5, speed: 0, steps: 0, chunk: 1 }
/** One press away, to begin from: fine grain that shimmers slowly, and gas with a little speckle in it. */
export const SUGGESTED: Texture = { grain: 0.09, size: 1.5, speed: 5, steps: 40, chunk: 1 }

/** What the sky is drawn with now. The sliders write to it. */
export const texture: Texture = { ...NO_TEXTURE }

/** Whether this page was opened to try textures: with `?textures`, or `?texture`. */
export function tryingTexture(): boolean {
  if (typeof window === 'undefined') return false
  const asked = new URLSearchParams(window.location.search)
  return asked.has('textures') || asked.has('texture')
}

const TILE = 256
let tile: HTMLCanvasElement | null = null

/** A square of specks, each lighter or darker than what is under it by a chance amount. */
function specks(): HTMLCanvasElement | null {
  if (tile) return tile
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = TILE
  const g = canvas.getContext('2d')
  if (!g) return null
  const image = g.createImageData(TILE, TILE)
  for (let i = 0; i < image.data.length; i += 4) {
    const light = Math.random() < 0.5 ? 255 : 0
    image.data[i] = image.data[i + 1] = image.data[i + 2] = light
    image.data[i + 3] = Math.round(Math.random() * 255)
  }
  g.putImageData(image, 0, 0)
  tile = canvas
  return canvas
}

/** Lays the grain over everything that has been drawn. `still` holds it where it is. */
export function grainOver(g: CanvasRenderingContext2D, width: number, height: number, seconds: number, still: boolean) {
  if (texture.grain <= 0) return
  const from = specks()
  if (!from) return
  const pattern = g.createPattern(from, 'repeat')
  if (!pattern) return
  const size = Math.max(0.5, texture.size)
  // Each change shows another part of the same square: enough that no speck is seen twice running.
  const turn = still || texture.speed <= 0 ? 0 : Math.floor(seconds * texture.speed)
  const dx = (turn * 97) % TILE
  const dy = (turn * 57) % TILE
  g.save()
  g.imageSmoothingEnabled = false
  g.globalCompositeOperation = 'source-over'
  g.globalAlpha = Math.min(1, texture.grain)
  g.scale(size, size)
  g.translate(-dx, -dy)
  g.fillStyle = pattern
  g.fillRect(dx, dy, width / size + 1, height / size + 1)
  g.restore()
}
