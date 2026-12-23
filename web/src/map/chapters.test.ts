import { expect, test } from 'vitest'

import {
  CHAPTERS,
  chapterFrom,
  chaptersOf,
  countsOf,
  leadsTo,
  nearest,
  shownIn,
  together,
  viewChapter,
  withoutTime,
  yearsOf,
} from './chapters'
import { link, mapOf, mark } from './testMap'
import type { Chapter, NodeDetail, Relationship } from './types'

const said = (id: string, chapters: Chapter[], more = {}) => mark(id, { chapters, placed_by: 'said', ...more })

const mum = said('Mum', ['childhood', 'adolescence', 'adulthood'], { evidence_count: 6 })
const swing = said('the swing', ['childhood'], { evidence_count: 2 })
const exam = said('the exam', ['adolescence'])
const job = said('the job', ['adulthood'])
const worry = mark('worry', { evidence_count: 3 })
const MAP = mapOf(
  [mum, swing, exam, job, worry],
  [
    link('Mum', 'the swing', { chapters: ['childhood'] }),
    link('Mum', 'the job', { chapters: ['adulthood'] }),
    link('the swing', 'the job', { crosses: true }),
    link('worry', 'Mum', { chapters: ['childhood', 'adolescence', 'adulthood'] }),
    link('worry', 'the swing', { chapters: ['childhood'] }),
  ],
)

test('a chapter shows what was lived in it, and what is in several is in each of them', () => {
  expect(viewChapter(MAP, 'childhood').hidden).toEqual(new Set(['the exam', 'the job', 'worry']))
  expect(viewChapter(MAP, 'adolescence').hidden).toEqual(new Set(['the swing', 'the job', 'worry']))
  for (const chapter of CHAPTERS) expect(viewChapter(MAP, chapter).hidden.has('Mum')).toBe(false)
})

test('what has no time is never given one: it is shown in the last chapter, set apart', () => {
  expect(viewChapter(MAP, 'adulthood').hidden.has('worry')).toBe(false)
  expect(viewChapter(MAP, 'adulthood').faint).toEqual(new Set(['worry']))
  expect(viewChapter(MAP, 'childhood').faint).toEqual(new Set())
  expect(withoutTime(MAP).map((one) => one.id)).toEqual(['worry'])
  // Nor is it counted as belonging there.
  expect(countsOf(MAP)).toEqual({ childhood: 2, adolescence: 2, adulthood: 2 })
})

test('each chapter has its own connections, and one that crosses is in none', () => {
  const ids = (chapter: Chapter) => viewChapter(MAP, chapter).links.map((one) => one.id)
  expect(ids('childhood')).toEqual(['Mum>the swing'])
  expect(ids('adolescence')).toEqual([])
  expect(ids('adulthood')).toEqual(['Mum>the job', 'worry>Mum'])
})

test('a part of life is as bright as what is known of it in that chapter', () => {
  expect(viewChapter(MAP, 'childhood').light.work).toBeCloseTo(0.5 * Math.sqrt(8 / 13))
  expect(viewChapter(MAP, 'childhood').light.love).toBe(0)
})

test('a connection is shown where both its ends are, or where it was said to be', () => {
  expect(together([], ['childhood', 'adulthood'], ['adulthood'])).toEqual(['adulthood'])
  expect(together(['childhood'], CHAPTERS, CHAPTERS)).toEqual(['childhood'])
  // What was said cannot put it where its ends are not.
  expect(together(['adolescence'], ['childhood'], CHAPTERS)).toEqual(['childhood'])
  expect(together([], ['childhood'], ['adulthood'])).toEqual([])
})

test('the nearest chapter is the way to something that is not here', () => {
  expect(nearest(['childhood', 'adolescence'], 'adulthood')).toBe('adolescence')
  expect(nearest(['childhood', 'adulthood'], 'adolescence')).toBe('childhood')
  expect(nearest(['adulthood', 'childhood'], 'adolescence')).toBe('childhood')
  expect(shownIn(worry)).toEqual(['adulthood'])
})

test('the connections of one concept know their chapters too', () => {
  const node = { chapters: ['adulthood'], placed_by: 'said' } as unknown as NodeDetail
  const to = (more: Partial<Relationship>) => ({ chapters: [], crosses: false, other_chapters: [], ...more }) as unknown as Relationship
  expect(chaptersOf(node, to({ other_chapters: ['childhood', 'adulthood'] }))).toEqual(['adulthood'])
  expect(chaptersOf(node, to({}))).toEqual(['adulthood'])
  const away = to({ crosses: true, other_chapters: ['childhood', 'adolescence'] })
  expect(chaptersOf(node, away)).toEqual([])
  expect(leadsTo(away, 'adulthood')).toBe('adolescence')
})

test('the years follow from the year of birth and the ages, and are left out without one', () => {
  const set = { birth_year: 1990, adolescence_from: 13, adulthood_from: 18 }
  expect(CHAPTERS.map((one) => yearsOf(one, set))).toEqual(['1990 to 2002', '2003 to 2007', 'from 2008'])
  expect(yearsOf('childhood', { ...set, birth_year: null })).toBeNull()
})

test('an address that names no chapter is the whole life', () => {
  expect(chapterFrom('childhood')).toBe('childhood')
  expect(chapterFrom('retirement')).toBeNull()
  expect(chapterFrom(null)).toBeNull()
})
