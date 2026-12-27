/** A stand-in for the browser's recorder: it "records" a few invented bytes. */
export class FakeRecorder {
  static isTypeSupported = (type: string) => type === 'audio/webm;codecs=opus'
  state = 'inactive'
  mimeType: string
  ondataavailable: ((event: { data: Blob }) => void) | null = null
  onstop: (() => void) | null = null
  constructor(_stream: unknown, options?: { mimeType?: string }) {
    this.mimeType = options?.mimeType ?? ''
  }
  start() {
    this.state = 'recording'
  }
  stop() {
    this.state = 'inactive'
    this.ondataavailable?.({ data: new Blob(['invented sound'], { type: this.mimeType }) })
    this.onstop?.()
  }
}

/** The one microphone of a stream. `end` takes it away, as a phone call does. */
export function fakeTrack(stop: () => void) {
  const track = Object.assign(new EventTarget(), { stop })
  return { track, end: () => track.dispatchEvent(new Event('ended')) }
}
