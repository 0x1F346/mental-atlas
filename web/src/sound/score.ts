// What the drone plays: a few long chords that melt into one another over one low note,
// and now and then a far bell. Nothing in it repeats, and nothing in it hurries.

export interface Note {
  kind: 'pad' | 'bell'
  /** Seconds from the beginning. */
  at: number
  /** How long until it has quite gone. */
  lasts: number
  hz: number
  /** 0 to 1. */
  loud: number
  /** -1 (left) to 1 (right). */
  side: number
}

/** The low note under everything, a D, tuned a shade below concert pitch for warmth. */
export const ROOT = 72.08

/** A pitch, in semitones above the low note. */
export function pitch(semitones: number): number {
  return ROOT * Math.pow(2, semitones / 12)
}

/** Open chords that all sit well over a held D, in semitones above it. */
const CHORDS: readonly (readonly number[])[] = [
  [12, 19, 26, 28],
  [9, 21, 24, 31],
  [7, 19, 23, 26],
  [12, 17, 21, 28],
  [7, 14, 21, 24],
]
/** A scale with no half steps, so that any bell goes with any chord. */
const BELLS: readonly number[] = [36, 38, 40, 43, 45, 48]

const CHORD_LASTS = { least: 15, most: 22 }
const BELL_EVERY = { least: 9, most: 26 }

/**
 * The music as an endless list of notes, in the order they begin. `random` decides which:
 * the same numbers always give the same music.
 */
export function* score(random: () => number): Generator<Note, never> {
  const between = (least: number, most: number) => least + random() * (most - least)
  let chord = 0
  let nextChord = 0
  let nextBell = between(14, 24)
  for (;;) {
    if (nextBell < nextChord) {
      yield {
        kind: 'bell',
        at: nextBell,
        lasts: between(6, 9),
        hz: pitch(BELLS[Math.floor(random() * BELLS.length)] ?? 36),
        loud: between(0.25, 0.7),
        side: between(-0.7, 0.7),
      }
      nextBell += between(BELL_EVERY.least, BELL_EVERY.most)
      continue
    }
    const lasts = between(CHORD_LASTS.least, CHORD_LASTS.most)
    const notes = (CHORDS[chord] ?? [12])
      .map((semitones, index) => ({
        kind: 'pad' as const,
        // They do not all come in at once: a chord opens like a hand.
        at: nextChord + index * between(0.6, 1.8),
        // Long enough to lie under the beginning of the next.
        lasts: lasts + between(7, 10),
        hz: pitch(semitones),
        loud: between(0.6, 1) / (1 + index * 0.22),
        side: (index % 2 ? 1 : -1) * between(0.15, 0.55),
      }))
      .sort((a, b) => a.at - b.at)
    // A bell may fall while the chord is still opening. It is left out, not made to wait.
    const open = notes.at(-1)?.at ?? nextChord
    if (nextBell < open) nextBell = open + between(1, 6)
    yield* notes
    nextChord = Math.max(nextChord + lasts, open)
    // On to any other chord, never the same one twice.
    chord = (chord + 1 + Math.floor(random() * (CHORDS.length - 1))) % CHORDS.length
  }
}
