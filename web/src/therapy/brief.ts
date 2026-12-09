import type { InsightParagraph } from '../api/client'

/** The parts of a brief, in the order they are shown, with their headings. */
export const SECTION_TITLES: Record<string, string> = {
  since: 'What came up since the last session',
  found: 'What the atlas found, as guesses',
  homework: 'Homework still open',
  flagged: 'Things I wanted to bring up',
}
const ORDER = Object.keys(SECTION_TITLES)

/** A brief's lines grouped by part, in the order above. A part with no line is left out. */
export function sectionsOf(paragraphs: InsightParagraph[]): [string, InsightParagraph[]][] {
  const groups = new Map<string, InsightParagraph[]>()
  for (const paragraph of paragraphs) {
    const section = paragraph.section ?? 'since'
    groups.set(section, [...(groups.get(section) ?? []), paragraph])
  }
  return [...groups.entries()].sort(([a], [b]) => place(a) - place(b))
}

function place(section: string): number {
  const index = ORDER.indexOf(section)
  return index === -1 ? ORDER.length : index
}

/**
 * The built brief as plain text, for the owner to edit. Quotes are the owner's own
 * words; a therapist's are marked as theirs.
 */
export function briefAsText(when: string, paragraphs: InsightParagraph[], notes: string): string {
  const out: string[] = [`Brief for my session on ${when}`, '']
  for (const [section, lines] of sectionsOf(paragraphs)) {
    out.push(SECTION_TITLES[section] ?? section)
    for (const line of lines) {
      out.push(`- ${line.text}`)
      for (const cited of line.cited) {
        if (cited.kind !== 'statement') continue
        const who = cited.speaker_role === 'therapist' ? 'My therapist: ' : cited.speaker_role === 'other' ? 'Someone else: ' : ''
        out.push(`    ${who}"${cited.text}"`)
      }
    }
    out.push('')
  }
  if (notes.trim()) out.push('My notes', notes.trim(), '')
  return out.join('\n').trimEnd() + '\n'
}
