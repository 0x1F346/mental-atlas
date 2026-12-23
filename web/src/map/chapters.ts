// The atlas one chapter of a life at a time (D-121). A chapter is a way of looking: it
// hides what was not lived in it and moves nothing. Where a rune belongs was worked out by
// the API; this only decides what is shown.
import type { LifeArea } from '../api/generated/vocabulary'
import type { Chapter, Landmark, Link, MapDocument, NodeDetail, Relationship } from './types'

/** In the order they are lived. */
export const CHAPTERS: readonly Chapter[] = ['childhood', 'adolescence', 'adulthood']
export const CHAPTER_NAMES: Record<Chapter, string> = {
  childhood: 'Childhood',
  adolescence: 'Adolescence',
  adulthood: 'Adulthood',
}
/** Where a thing with no time yet is shown, quietly, until somebody says when it was. */
const UNTIL_SAID: Chapter = 'adulthood'

export function chapterFrom(value: string | null): Chapter | null {
  return CHAPTERS.find((chapter) => chapter === value) ?? null
}

type Placed = Pick<Landmark, 'chapters' | 'placed_by'>

/** The chapters a rune is shown in. One without a time is shown in the last. */
export function shownIn(placed: Placed): readonly Chapter[] {
  return placed.placed_by === 'none' ? [UNTIL_SAID] : placed.chapters
}

/**
 * The chapters a connection is shown in: those both ends are in, or fewer when it was said
 * to be about some of them. None when its ends are never in the same chapter.
 */
export function together(
  said: readonly Chapter[],
  one: readonly Chapter[],
  other: readonly Chapter[],
): readonly Chapter[] {
  const both = CHAPTERS.filter((chapter) => one.includes(chapter) && other.includes(chapter))
  const narrowed = both.filter((chapter) => said.includes(chapter))
  return narrowed.length > 0 ? narrowed : both
}

/** The nearest of these chapters to one of them; the earlier when two are as near. */
export function nearest(chapters: readonly Chapter[], from: Chapter): Chapter {
  const far = (chapter: Chapter) => Math.abs(CHAPTERS.indexOf(chapter) - CHAPTERS.indexOf(from))
  const [first = UNTIL_SAID, ...rest] = CHAPTERS.filter((chapter) => chapters.includes(chapter))
  return rest.reduce((best, chapter) => (far(chapter) < far(best) ? chapter : best), first)
}

export interface ChapterView {
  /** Runes that were not lived in this chapter. */
  hidden: ReadonlySet<string>
  /** Runes shown here only because nothing says when they were. */
  faint: ReadonlySet<string>
  links: readonly Link[]
  /** How lit each part of life is in this chapter. */
  light: Partial<Record<LifeArea, number>>
}

export function viewChapter(map: MapDocument, chapter: Chapter): ChapterView {
  const hidden = new Set<string>()
  const faint = new Set<string>()
  const places = new Map<string, readonly Chapter[]>()
  const said = new Map<LifeArea, { here: number; ever: number }>()
  for (const mark of map.landmarks) {
    const chapters = shownIn(mark)
    places.set(mark.id, chapters)
    const here = chapters.includes(chapter)
    if (!here) hidden.add(mark.id)
    else if (mark.placed_by === 'none') faint.add(mark.id)
    if (mark.is_self) continue
    const sum = said.get(mark.life_area) ?? { here: 0, ever: 0 }
    sum.ever += mark.evidence_count
    if (here) sum.here += mark.evidence_count
    said.set(mark.life_area, sum)
  }
  return {
    hidden,
    faint,
    links: map.links.filter((link) =>
      together(link.chapters, places.get(link.from_id) ?? [], places.get(link.to_id) ?? []).includes(chapter),
    ),
    light: Object.fromEntries(
      map.regions.map((region) => {
        const { here, ever } = said.get(region.key) ?? { here: 0, ever: 0 }
        // Eased, so that a part of life with one memory in it does not look unlived.
        return [region.key, ever > 0 ? region.light * Math.sqrt(here / ever) : 0]
      }),
    ),
  }
}

/** The chapters a chosen concept's connection is shown in. */
export function chaptersOf(node: NodeDetail, relationship: Relationship): readonly Chapter[] {
  const other = relationship.other_chapters.length > 0 ? relationship.other_chapters : [UNTIL_SAID]
  return together(relationship.chapters, shownIn(node), other)
}

/** Where a connection leads that no chapter shows whole, seen from the one that is open. */
export function leadsTo(relationship: Relationship, from: Chapter): Chapter {
  return nearest(relationship.other_chapters, from)
}

/** Everything nobody has given a time to yet, the most spoken of first. */
export function withoutTime(map: MapDocument): Landmark[] {
  return map.landmarks
    .filter((mark) => mark.placed_by === 'none' && !mark.is_self)
    .sort((a, b) => b.evidence_count - a.evidence_count || a.name.localeCompare(b.name))
}

/** How many runes each chapter holds, not counting those only shown there for now. */
export function countsOf(map: MapDocument): Record<Chapter, number> {
  const counts = { childhood: 0, adolescence: 0, adulthood: 0 }
  for (const mark of map.landmarks) {
    if (mark.is_self || mark.placed_by === 'none') continue
    for (const chapter of mark.chapters) counts[chapter] += 1
  }
  return counts
}

/** The years a chapter covers, once the year of birth is known. */
export function yearsOf(chapter: Chapter, set: MapDocument['chapters']): string | null {
  if (set.birth_year === null) return null
  const teens = set.birth_year + set.adolescence_from
  const grown = set.birth_year + set.adulthood_from
  if (chapter === 'childhood') return `${set.birth_year} to ${teens - 1}`
  return chapter === 'adolescence' ? `${teens} to ${grown - 1}` : `from ${grown}`
}
