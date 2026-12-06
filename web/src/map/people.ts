/** How a person is shown: who they are to the owner, and the names worth listing. */

function plain(text: string): string {
  return text
    .toLowerCase()
    .replace(/^(my|the|the owner's|owner's|their)\s+/, '')
    .replace(/[^a-z0-9 ]/g, '')
    .trim()
}

/** Who this person is to the owner, when it is stored. */
export function relationshipOf(attributes: Record<string, unknown>): string | null {
  const value = attributes.relationship_to_owner
  return typeof value === 'string' && value.trim() ? value.trim() : null
}

/** Other names worth showing: one that only restates the relationship ("my father") is left out. */
export function namesToShow(aliases: string[], relationship: string | null): string[] {
  if (!relationship) return aliases
  return aliases.filter((alias) => plain(alias) !== plain(relationship))
}
