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

/**
 * Other names worth showing. One that only restates who the person is ("my father") is left
 * out, and so is every "my ..." once `who` says it under the name.
 */
export function namesToShow(aliases: string[], relationship: string | null, who: string | null = null): string[] {
  return aliases.filter(
    (alias) => !(relationship && plain(alias) === plain(relationship)) && !(who && /^(my|the owner's)\s/i.test(alias)),
  )
}
