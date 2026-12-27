/** The number to call in one piece of what the owner wrote, or null when it is not one. */
export function numberIn(piece: string): string | null {
  const text = piece.trim()
  // Hours are written much like numbers: "9-17", "08.00-16.00".
  if (/^\d{1,2}([.:]\d{2})?\s*-\s*\d{1,2}([.:]\d{2})?$/.test(text)) return null
  // A short number, such as a crisis line's, has nothing in it but digits.
  if (/^\d{3,4}$/.test(text)) return text
  const digits = text.replace(/[\s().-]/g, '')
  return /^\+?\d{5,15}$/.test(digits) ? digits : null
}

/** The first number to call in what the owner wrote about reaching someone, as a link. */
export function phoneLink(contact: string): string | null {
  for (const piece of contact.split(/[,;\n]/)) {
    const digits = numberIn(piece)
    if (digits) return `tel:${digits}`
  }
  return null
}
