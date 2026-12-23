# The cosmos: visual direction

Written 2026-12-22 from the owner's answers. The owner approved the prototype on 2026-12-23
and it is built into the app: D-120 in `docs/DECISIONS.md` says how, and where the app
differs. The files here are the prototype as it was approved, kept for comparison. Open
`index.html`; everything in it is invented.

## Settled by the owner

- The look is space: a large dark void that fills with constellations.
- One world with calm panels: the atlas is explored by flying through it, and everyday
  tools open as panels over the same sky, which dims behind them.
- Runes become carved or drawn glyphs, so that types stop looking alike.
- The aim is to make a very large amount of knowledge easy to understand and navigate.
  The Obsidian graph references are for colour and mood only; they are too cluttered.
- Ljós stays as he is for now and is built on top later.
- Pages and user journeys are overhauled one at a time, after this.

### Mood (owner's notes, 2026-12-23)

- Right already: the colours, the overall feel, and background stars that shift with depth.
- The regions are part of the universe, not laid on top of it. They are large, fade out
  gradually, and overlap so that their colours blend at the edges.
- The universe is never an empty background: small colourful galaxies are scattered
  through it, without distracting.
- It is alive: the gas shifts slowly and the stars twinkle very slightly.
- All of it stays light. Nothing is in your face.
- The mood is settled first; everything else gets small tweaks afterwards.

How the prototype does it (`void.js`): one shader draws a single field of gas that all six
regions tint, over a fainter field further away. Without WebGL it falls back to soft pools
of colour. With reduced motion everything holds still. None of the background is
information: only runes, their lines and their names are.

## Proposed in the prototype, for the owner to judge

- Four distances: universe, life area, constellation, rune. Each shows only its own level.
- Colour says which life area. The glyph says which type. Brightness says how much is known.
- Constellations are the existing themes (M17). A guess has dashed lines until it is kept.
- Outline by status: solid for stated, double for observed, dashed for a guess.
- Relationships show inside a constellation. Those that cross the sky show only for the
  chosen rune, with a sign at the edge of the screen for each one out of view.
- A pattern or tension is drawn as a route across the sky, and everything else goes quiet.
- One panel on the left always says where you are and what is here. It is also the
  keyboard and screen-reader way through the map.
- New runes arrive in the sky only after review (rule 18).
- Positions never move.
- Thirteen glyphs, one for each core type, drawn for this. None is a real futhark letter
  (see "Runes" in `docs/plan/IDEAS.md`).

## Not covered

- Keeping a constellation, or naming or dismissing one, is not in the app today.
- Real data: a real session will be less tidy than this sample or the demo (`make demo`).
- Speed with thousands of runes on a phone.
- Ljós, the timeline, and every page other than the map.
