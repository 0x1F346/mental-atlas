// Reads the reply stream of a conversation turn: one JSON event to a line.
import type { TurnEvent } from '../api/client'

export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<TurnEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let pending = ''
  for (;;) {
    const { done, value } = await reader.read()
    pending += decoder.decode(value, { stream: !done })
    const lines = pending.split('\n')
    pending = lines.pop() ?? ''
    for (const line of lines) {
      if (line.trim()) yield JSON.parse(line) as TurnEvent
    }
    if (done) break
  }
  if (pending.trim()) yield JSON.parse(pending) as TurnEvent
}
