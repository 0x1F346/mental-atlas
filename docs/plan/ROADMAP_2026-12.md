# Roadmap from the owner's notes (2026-12-26)

Made from four pages of the owner's handwritten notes and their answers to
fifty-one questions. The owner agreed to the order and
to the points in section 10 on 2026-12-26 (D-143); the details of each item are settled
when it is built. The plans (`IMPLEMENTATION_PLAN_V2.md`)
still hold where this is silent.

**Built on 2026-12-26 and 27** (D-141, D-144 to D-155): item 1, and items 3 to 11 of
sections 1 and 2. Every prompt that came with them is a draft the owner has not read, and
no real model has been given one yet. Sections 4 to 8 are kept as they were proposed;
where what was built differs, the decision says so. Item 2 is the owner's. Section 3 has
not been started.

The owner's aim, in their words: help the user find clarity, with a companion on the
way. An atlas that becomes "a big messy web of runes and lines" has failed.

## 1. Now: before and during the owner's own sessions

In this order.

1. **Review shows "0 of 0 decided".** Two sources wait for review with nothing in them.
   Likely cause, not confirmed on the owner's data: a source the pipeline found nothing
   in still waits for a commit. Such a source should say "nothing was found in this" and
   leave the queue by itself.
2. **The owner tests with real sessions and other inputs.** What they find is fixed as
   it comes. This is the test of the current screens too.
3. **How the atlas changes over time** (section 4). The most important open design.
4. **Review, redesigned with the owner** (section 5): clearer words, and the pipeline
   proposing changes to what is already there, each one decided by the owner and counted.
5. **Keeping the atlas light** (section 6): measures and limits, judged on real data.

## 2. Next: once the core holds

6. **Questions after an input** (section 7): a short list of questions the pipeline
   leaves after processing, in "For today", answered in a box, dismissable with a reason.
7. **"Ask Ljós about this."** A button on the card of a rune, a connection or a
   constellation that opens the conversation with that item already given to him, shown
   as a chip above the box that can be taken off. So "what do you think about this?"
   needs no explaining.
8. **Record in the app.** Start, say what it is (therapy session, voice journal, other),
   record, name it, keep or discard with "are you sure?". In the browser first.
9. **A framework for Ljós, as a setting.** It changes how he asks, answers and guides
   an input. The atlas stays as it is. What he reads through a framework stays a
   hypothesis. Which frameworks: the owner said "core psychological ones"; a first list
   to agree (for example psychodynamic, CBT, IFS, person-centred). Touches the persona,
   which needs the owner's approval.
10. **Teaching the app** (section 8).
11. **Many runes chosen at once**: when much is shared, the summary is a mess. Proposal
    to try after testing: group what is shared by kind, show the five with most behind
    them, and fold the rest under "and N more".

## 3. For a soft launch to friends and early testers

12. **Accounts**: sign-up, a profile with the usual details and an icon.
13. **Roles, prepared and not built**: a patient can let a therapist see and query all
    of their atlas, and take that back. Every table already has `user_id` and row-level
    security, so this is a table of grants that the policies read. Until then, nothing
    new may assume that the person looking is the person the data belongs to.
    Organisations (businesses, schools) later.
14. **Data protection, said plainly to the user**: one page, shown at sign-up and always
    reachable, saying what is stored, where, which outside services see what (speech to
    text, the models, embeddings), how long, and how to export and erase (both exist).
    Mental health data is special category data in UK and EU law: before strangers use
    it this needs explicit consent, agreements and retention settings with each
    provider, registration with the ICO, and a lawyer's look. Not legal advice.
15. **Hosting.** Today it runs on the owner's machine (M6-T1 is still open).
16. **Feedback from inside the app**: "Send feedback" in the top bar, a box of text, the
    page it was sent from, and nothing from the atlas unless the user attaches it.
    Discord beside it for talk.
17. **A voice conversation with Ljós**, in the browser and on a phone, built to be a
    good first time talking to an AI. New paid use of speech services; a milestone of
    its own. The owner's example: dictating, and being asked follow-up questions.
18. **A native phone app.** The owner wants native. Cheapest way there: make the web app
    good on a phone first, then wrap or rebuild.
19. **MCP, read-only**: query the atlas from Claude. Through the same read path as Ljós.
20. Name, logo, site, a sign-up page that keeps some mystery, pricing and payments,
    socials: the owner's, once the name is settled. The company's registered business
    sector (SIC code) can be changed at the next confirmation statement if needed.

## 4. How the atlas changes over time (proposal)

The owner's example: runes about struggles in a relationship, and months later the
relationship is repaired. Erase, update, or keep?

- **Nothing is erased or rewritten.** What was true stays what was true then. This is
  already the rule (3, 4, 20) and the record of having come through something is worth
  keeping.
- **A rune that no longer holds is marked as past, with when.** The vocabulary already
  has this for some types (`time_status`: current, past, tentative), and a connection
  already has a from and a to. It would be extended to every type that can end.
- **What changed is its own rune or connection**, linked to what it came after. The
  repair is on the map, and so is what it repaired.
- **The atlas shows now by default.** What is past is faint, or not drawn, until a time
  is chosen on the slider that already holds the chapters. So an atlas gets lighter as
  things are worked through, and the past is one step away.
- **The pipeline notices and proposes, the owner decides.** When new material says
  something has ended or changed, Review shows "this seems to have changed: mark X as
  past?" with the words it rests on. Never by itself.
- **A constellation whose runes are mostly past** is shown as past as a whole.

## 5. Review

What the two unclear things are today:

- **"Relationship"** is a connection between two runes that a source proposes ("going
  quiet" follows "being watched"). Approving it draws that line.
- **"Split off as new"** appears when the pipeline decided that something said is a rune
  already in the atlas ("Joins X"). Approving adds the new words to X. Splitting off
  says: no, this is a different thing, make a new rune.

Proposed:

- "Relationship" becomes "Connection", written as a sentence.
- A join asks one plain question with two answers: "Same as X" or "Different: a new rune".
- Each item says in one line what approving it will do.
- The pipeline may propose every kind of change, as the owner asked: add, join, change
  (name, type, part of life), mark as past, merge two runes, delete. Each is a proposal
  with the words it rests on. The owner's approval is the edit, and is logged as theirs.
  Today it proposes only add and join.
- Every verdict is counted by kind of proposal, so the owner can see how often each
  kind is right. The quality report in Review already counts approvals and rejections.

## 6. Keeping the atlas light

To judge on the owner's real sessions, not before:

- Count per source: runes proposed, joined, new; and how many new ones the owner rejects.
- A rune with a single mention is drawn only close up, never from the whole Universe.
- Near-duplicates are proposed for merging in Review.
- Past things leave the default view (section 4).
- If one session still floods the map: a stricter bar for what becomes a rune at all.

## 7. Questions after an input

What exists: **Curiosity** (M15). Code, with no model, finds the parts of life the atlas
knows least about. Ljós may raise one in a conversation, in his own words, one per
reply, within tiers of sensitivity. There is no list to see, and it is not tied to any
session.

What the owner describes is different and worth having beside it: questions about the
gaps in one particular input.

- A stage after extraction reads what the source proposed and what is near it in the
  atlas, and writes questions, or none. "None" is a valid result and is tested for.
- Each question belongs to its source and names the runes it is about.
- They are listed in "For today". Each can be answered in a box or dismissed, with an
  optional reason. Reasons are only recorded for now.
- An answer is the owner's own words, so it becomes a small source of its own and goes
  through the pipeline and Review like any other. That is how it reaches the atlas as
  new runes, joins or proposed changes (section 5).
- Curiosity stays as it is for conversations. Later Ljós could also draw on this list.
- Costs: one more model call per source, a new table, and a new kind of source, which
  is a vocabulary change.

## 8. Teaching the app

No tour of buttons. Proposal:

- The first meeting with Ljós already exists: he introduces himself, listens, and the
  first runes light up. That is the introduction.
- After it, a hint at the moment each thing first matters, once each: the first rune
  ("press it"), the first constellation, the first thing in Review.
- "How this works", one short page, always reachable.
- An invented life to look around in before adding anything of one's own (the demo
  already has one).

## 9. Later, written down so they are not lost

Also in `IDEAS.md`.

- Ljós's look changing with his framework (reading glasses, a cigar). Needs pictures.
- Reasons for dismissing a question teaching Ljós what not to ask.
- IFS parts: declared by the owner or proposed by the pipeline, with a profile (name,
  role, what it protects, when it shows), and connections to the self. Suggested look:
  bodies in orbit around the owner's star. A new type in the vocabulary. Pictures made
  by a model, later still.
- An interface for children, with a softer Ljós. To be thought through on its own.
- The owner's own chapters. How often check-ins ask.
- A preview on pointing at a rune.
- Summaries of a constellation or a person written by a model (D-137, step 3).
- Organisation accounts.

## 10. The owner's word (2026-12-26, D-143)

1. Past things on the default view: faint for now; changed as the owner tests. New
   runes must be able to become the new bright stars and constellations. Finer steps on
   the slider than chapters will probably be wanted.
2. What was worked through is "resolved", its own word beside "past". Vocabulary
   change, approved, applied when it is built.
3. The pipeline may propose changes and deletions to runes already in the atlas, for
   the owner to decide in Review. Approved.
4. Questions after an input: a new kind of source for an answer, and one more model
   call per source. Approved.
5. The two "0 of 0" items were a journey note and a conversation in which nothing was
   found. Fixed (D-141).

"Split off as new" is now "Make new rune" (D-142). Legal and data: `LEGAL_AND_DATA.md`.
