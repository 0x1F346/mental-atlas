export interface Piece {
  text: string
  hit: boolean
}

/** A text cut at every place it holds the words looked for, whatever their capitals. */
export function cut(text: string, words: string): Piece[] {
  const wanted = words.trim().replace(/\s+/g, ' ')
  if (!wanted) return [{ text, hit: false }]
  const pattern = wanted.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/ /g, '\\s+')
  // With the words in a group, `split` gives them back at every second place.
  return text
    .split(new RegExp(`(${pattern})`, 'giu'))
    .map((piece, index) => ({ text: piece, hit: index % 2 === 1 }))
    .filter((piece) => piece.text !== '')
}
