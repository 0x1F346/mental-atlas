# Ideas

Ideas the owner wants kept, not yet planned. Nothing here is a decision or a task.
An idea moves into a plan only when the owner says so, and is then logged in
`docs/DECISIONS.md`.

## The atlas as a tree (2026-12-06)

The map could one day become a tree like Yggdrasil: the owner is the trunk, and
the aspects of their life are the branches.

- Open: whether the tree replaces the map or sits beside it as a second view.
- What it would mean for the build: the map is drawn behind the `MapRenderer`
  interface, so a tree could be a second renderer over the same data. The life
  areas would become the main branches. Positions are stored per item today, so a
  tree would need its own layout.
- Why it appeals: it may be more beautiful, and it says something the map does
  not: everything grows from the owner.

## Constellations (2026-12-06)

Clusters of points that keep appearing together could be recognised over time and
shown as constellations.

- A constellation is found, not drawn by hand: it emerges from points that recur
  together across sources.
- It would be an AI inference, so it would be stored and shown as a hypothesis,
  and the owner could name it, keep it or dismiss it.
- Related existing plans: the pattern cards of Stage D (a pattern backed by two or
  more sources). Constellations could be how a pattern is shown on the map.

## Runes: one word for every point on the map (decided 2026-12-06, D-078)

Every point on the map is a **rune**, whether a person, an event, a feeling or a
goal: "these are your runes".

- Old Norse *rún* first means a secret, a mystery, a whispered counsel; the letter
  came second. In the *Hávamál* Odin wins the runes by hanging nine nights on
  Yggdrasil, so the word already belongs to the tree idea above.
- Considered and set aside: aspect (odd for a person or an event), landmark,
  ember, spark, star, lantern, seed.
- Do not draw real futhark characters as decoration without checking each one:
  a few carry extremist associations. The word itself does not.
- Words kept for later, not assigned to anything yet:
  - Stars: *stjarna* (Icelandic), the sparks of Muspell (in Norse myth the gods
    set sparks from the fire-realm in the sky as stars), *sidus* (Latin, a star
    or a constellation), *tara* (Sanskrit).
  - Buds: *brum* (Icelandic, the buds on a tree in spring), *gemma* (Latin, both
    bud and gem), *kalyx* (Greek). A bud could be a rune that is new or not yet
    confirmed.

## Ages and chapters: a map of the owner's life story (2026-12-06)

The atlas is sliced by time. Each slice is a view of the atlas, and the links
between slices are the point: a map of the owner's life story, used as a tool for
personal insight.

### What the owner has settled

- The problem: over time the owner will mention childhood friends, past lovers and
  much else. If every one becomes a rune on one map, the map becomes a mess.
  Showing one slice at a time keeps each view readable.
- Three ages come built in: childhood, adolescence, adulthood.
- Adulthood is divided into **chapters** that the owner defines, names and dates.
- Chapters can overlap and sit inside one another: a "university" chapter inside
  a "Barcelona" chapter, so the owner can drill in.
- Chapters are optional. Someone who wants it simple uses adulthood alone.
- Links across slices, in both directions. Selecting "anger" in adulthood shows,
  in the side panel, what from childhood and adolescence leads to it. Selecting
  "Steve", a childhood bully, shows the line from him to anger, through
  adolescence into adulthood.
- When the time of something cannot be worked out from what was said, Ljós asks
  after the session.

### Suggestions from Claude Code, none decided

How chapters could be stored:

- A chapter is a name, a start and an optional end (no end means "still going"),
  owned by the owner. The three ages are chapters too, worked out from a birth
  year, which the atlas does not hold yet. One kind of thing, not two.
- No parent field. "University is inside Barcelona" follows from the dates, so
  nesting and partial overlap need nothing extra, and moving a chapter's dates
  cannot leave it attached to the wrong parent.
- Childhood and adolescence could take chapters as well ("the years in the old
  house"). Nothing in the design needs them to be adulthood only.

How a rune lands in a chapter:

- A rune is not owned by one chapter. Anger runs through all of them. A chapter
  is a filter over evidence: a rune appears in a chapter when some statement
  about it is about that time. Statements already carry the period they are
  about (`about_from`).
- People remember chapters better than dates: "during university", "when I was
  about eight". So a statement should be datable by chapter as well as by date,
  and "about eight" should resolve to childhood without inventing a day.
- Undated material needs a home: an "undated" tray, not a guess. A wrong chapter
  is worse than none.
- A rune seen in one chapter (Steve) should look different from one that runs
  through several (anger). The ones that run through are the threads to follow,
  and following one from chapter to chapter is the drill-down.

Ljós asking when things happened:

- Rule 12 says the companion path never writes the atlas, and rule 13 says
  Ljós's words never become evidence. So Ljós may ask, but the answer must reach
  the atlas as the owner's own edit, logged like any other.
- Simplest form: after a session, the review window shows "When was this?" cards
  for undated runes, each answered by picking a chapter (or "not sure"). This is
  the same pattern as the "Who is this?" card planned in M6F-T6. Ljós raising
  the same questions in conversation comes later, with M11, and would still end
  in an owner-confirmed edit.
- A few questions per session, the ones that would place the most runes. It
  must not feel like a form, and it is not a notification.

Links across chapters:

- They already have a place to live: the "led to" and "came from" relationships
  and the connection view built in M6F-T10. The side panel would group what
  connects to a rune by chapter, oldest first.
- A link the model proposes between a childhood rune and an adult one is an
  inference: stored and shown as a hypothesis until the owner confirms it
  (rule 11). The Steve to anger line is exactly the kind of claim that must not
  be asserted for the owner.

With the other ideas:

- Tree: chapters could be height on the trunk, childhood at the roots; a nested
  chapter is a branch off a branch.
- Constellations: a constellation that holds across several chapters is a
  stronger pattern than one inside a single chapter.

Where it sits in the build: after the Stage A gate. It needs dated evidence from
more than one real session to be worth looking at. The first small step, when
the time comes, is the chapter list and a chapter filter on the existing map.

### Chapters and `time_status`

Vocabulary version 3 (D-075, M6F-T4, not yet approved) proposes `time_status`:
current, past or tentative, set by the owner on people, roles, situations and
groups. Claude Code's view: keep it as proposed. The two answer different
questions and work together.

- A chapter says **when the evidence is about**. `time_status` says **where the
  thing stands in the owner's life today**.
- Neither can be worked out from the other. A childhood friend who is still
  close appears in the childhood chapter and is current. An ex-partner may have
  evidence in the current chapter (still being talked about) and is past.
  "Tentative" is about the future, which no chapter covers.
- What chapters can do is suggest: a rune with evidence only in closed chapters
  is probably past. That is offered as a pre-filled answer for the owner to
  confirm, never set silently.
- What `time_status` does for the views: the current chapter shows what is
  current plus whatever was talked about in it, with past runes muted. Without
  the label, a slice cannot tell "still in my life" from "came up again".
- Not proposed: an "ended in chapter X" field. The last chapter with evidence
  already shows it.

## A separate pass that links a session to the atlas (2026-12-06)

The owner's sketch: a stronger model reads the session and creates its statements
and concepts; a cheaper model then links them to what the atlas already holds.

- Today linking is not its own step. The concepts call sees a shortlist of
  existing runes and does most of the linking itself; the small model only
  decides borderline matches (D-083).
- Splitting it would change the settled pipeline order, so it needs the owner's
  decision.
- What would show whether it is worth doing: the model comparisons of M6F-T13,
  in particular how often a cheaper concepts model reuses the right rune.

## An intro session that makes the universe yours (2026-12-23)

A first visit where the owner sets their name and so on, and chooses the colour of each
region of the universe.

- The cosmos prototype (`docs/design/cosmos`) takes each region's colours as plain values,
  so the sky, stars and glyphs can all follow a choice.
- Open: whether any colour is allowed or a set that stays readable and distinct; how it
  sits with the first meeting with Ljós (M12), which already introduces the space.

## From the owner's notebook (2026-12-26)

Kept for later; see section 9 of `ROADMAP_2026-12.md`.

- Ljós's look changing with the framework he is using (reading glasses, a cigar). Very
  low priority; needs pictures.
- The reason given for dismissing a question teaching Ljós what not to ask again.
- IFS parts as something in the atlas, with a profile each and connections to the self;
  perhaps bodies in orbit around the owner's star; pictures made by a model later.
- An interface for children, more conversational, with a softer Ljós.
- The owner's own chapters, and how often check-ins ask.
- A preview of a rune's connections on pointing at it.
- Organisation accounts (businesses, schools).
