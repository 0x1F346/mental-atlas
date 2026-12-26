/** A run of a transcript line: plain, or part of a quote that became a statement. */
export interface Piece {
  text: string
  quoted: boolean
}

/**
 * Cut a line's text at its quote spans. Spans that touch or overlap read as one,
 * so no word is marked twice.
 */
export function pieces(text: string, spans: { start: number; end: number }[]): Piece[] {
  const ordered = spans
    .map((span) => ({ start: Math.max(0, span.start), end: Math.min(text.length, span.end) }))
    .filter((span) => span.end > span.start)
    .sort((a, b) => a.start - b.start)
  const merged: { start: number; end: number }[] = []
  for (const span of ordered) {
    const last = merged[merged.length - 1]
    if (last && span.start <= last.end) last.end = Math.max(last.end, span.end)
    else merged.push({ ...span })
  }
  const out: Piece[] = []
  let at = 0
  for (const span of merged) {
    if (span.start > at) out.push({ text: text.slice(at, span.start), quoted: false })
    out.push({ text: text.slice(span.start, span.end), quoted: true })
    at = span.end
  }
  if (at < text.length) out.push({ text: text.slice(at), quoted: false })
  return out
}

/** Which piece the character at `offset` is in, or -1. */
export function pieceAt(parts: readonly Piece[], offset: number): number {
  let end = 0
  return parts.findIndex((piece) => offset < (end += piece.text.length))
}
