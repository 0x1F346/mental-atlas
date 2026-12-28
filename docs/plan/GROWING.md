# Keeping the atlas clear as it grows

Thoughts for the owner to read and argue with, written 2026-12-28. Nothing here is decided
or planned, and no code was changed for it. Every example is invented.

The question: we are fixing "too many runes, too many lines, blurred types" for one therapy
session. What happens to the same problems when sessions, journal entries, conversations
with Ljós and other material keep coming in for months?

## 1. The short version

- **One session has one problem: the same thing said several ways in one sitting.** Many
  sources have that problem and four more: the same thing said months apart, things that
  change, things that were only ever said once, and the sheer number of small reviews.
- **The fixes we are building now help, and are not enough.** They work inside one source.
  Nothing yet looks at the whole atlas and asks whether it still makes sense.
- **A healthy atlas stops growing quickly.** After the first weeks, most new material should
  land as evidence behind runes you already have. The number to watch is *new runes per
  source*: it should fall over time. If the twentieth journal entry still adds ten runes,
  the atlas is becoming a pile.
- **The mess is avoided by where things land and what is shown, not by storing less.**
  Everything said is kept as a quote. The question for each new thing is the lowest level
  that fits: a quote behind an existing rune, then a new rune, then a theme above runes.
- **The opposite failure is waiting on the other side.** "Lean towards one rune", applied
  for a year, turns a few runes into catch-alls that swallow distinct things. Over time the
  atlas needs a way to split as well as to merge.
- **The review is what breaks first.** A review per source is fine for a weekly session. For
  a daily journal and daily conversations it is a chore that stops being done.

My suggested order is in section 9, and my questions for you in section 10.

## 2. How a new source meets the atlas today

This is what the code does now, so the rest can refer to it.

| Step | What happens | The limit that matters later |
|---|---|---|
| Reading | The source is read in parts of 20 passages. Each part is shown a shortlist of what is already in the atlas. | The shortlist is **every person and group**, plus the **20 nearest** runes of all other types together. |
| Grouping | The whole source's new candidates are looked at once and brought together. It can also attach them to nearby runes already in the atlas. | It sees only runes this source came near. |
| Matching | Each new candidate is compared with the 5 most similar runes **of its own type**. | Very similar: joined without asking. Fairly similar: a small model decides. An exact name match is always joined. |
| Changes | A model is shown what the source touches (up to 80 runes) and may suggest a change: mark as past or resolved, rename, merge, retype, move, delete. | Only what this source touches. You decide each one. |
| Review | You approve by rune, then it is committed. | One review per source, while review is on for that kind. |
| After | Themes, patterns, tensions and blind spots are worked out over the whole atlas. | They add things above the runes. They never tidy the runes themselves. |

Also relevant:

- A rune's name and description are set by the first source that created it. Later sources
  add quotes and other names for it, and never rewrite it. Only you do (rule 4).
- Every other name a rune is given is kept, and an exact match on any of them joins
  automatically from then on.
- The map already places a rune by how many sources it appears in: one source at the rim,
  two in the middle, three or more at the core.
- Each rune and line records when it was last mentioned. Nothing uses that yet to make
  something quieter.
- A conversation with Ljós is one source that grows. Only your turns become quotes.

## 3. The same four problems, over time

### 3.1 Too many runes for one thing

Inside a session this is now mostly handled. Across sources it comes back in new forms.

- **The right rune is not on the shortlist.** With 30 runes, the 20 nearest nearly always
  include the one that matters. With 300, a part of a session that touches several subjects
  will often not be shown the rune it should reuse. The reader then makes a new one, and
  only the matching step can catch it.
- **Matching compares short names.** "Fear of letting my brother down" and "the dread when
  his name comes up on my phone" are the same thing to you. As two short texts they may not
  look alike enough to be compared at all.
- **A type mistake becomes a permanent duplicate.** Matching only compares within a type. If
  "to be left alone" is read as a need in March and as a feeling in June, the two are never
  put side by side. We saw exactly this wobble between runs today. So the type guide matters
  more over months than it does for one session.
- **The first telling names the rune for good.** Whatever words came first become the name
  everything later is compared with. A poor first name attracts the wrong things and misses
  the right ones.
- **Transcription makes twins of people.** A voice note that hears "Tomas" as "Thomas" makes
  a second person, since people are only joined on an exact name or a model's say-so.

### 3.2 Too few runes: the catch-all

This one does not exist in a single session. It is created by time.

- **Chains.** A is close to B, B to C, C to D. Each join is reasonable. A and D are not the
  same thing, and now they are one rune.
- **Names that act as magnets.** A rune "exhaustion from night shifts" picks up the other
  name "being tired". Six months later you are tired after a long hike, and it joins by
  exact name without anyone being asked.
- **The big words.** "Anxiety", "stress" and "work" attract everything. After a year such a
  rune has 80 quotes and says nothing.

The scorecard has a measure for this inside one session ("two things in one rune"). There
is nothing yet that looks for it across sources, and nothing that proposes a split.

### 3.3 Too many lines

- **People become hubs.** Every feeling, belief and event that involves your brother gets a
  line to him. Each one says something by itself. Fifty of them on screen say nothing.
- **Lines pile up in kinds.** Over time the same two runes collect "led to" one way, "led
  to" the other way, and "conflicts with". All were said once, by you, on different days.
- **A line said once looks like a line said ten times.** The same problem as runes said once.

This is mostly a matter of what is drawn. The map could draw the lines that were said in two
or more sources, and the rest when you select a rune.

### 3.4 Types that drift

- **Done once, then done again.** Something you did once is an Event. The third time, it is
  a Behaviour. The type was right both times.
- **A position that lasts.** Where you stand on an open question is evidence behind the
  question. Once the question is decided, what remains may well be a belief.
- **A circumstance that ends.** "Working nights" stops. The rune should become past, not
  vanish, and the feelings that hung on it should stop looking current.

So types are not only blurred by a model's reading. They also move as your life does, and
the atlas needs a routine way to propose "this is now something else".

## 4. What is new with many sources

### 4.1 Things change, and the atlas only adds

This is the heart of "track my progress".

- **Silence is not evidence**, and rightly so: one good week must never mark a fear as
  resolved. But it means a fear you worked through and simply stopped mentioning stays
  exactly as it was. After two years the atlas shows everything you ever felt as if it were
  all true today.
- **Progress lives in the dates.** "You said this six times between January and March, and
  not since" is the single most useful thing the atlas could show about a rune. The quotes
  and their dates are already stored. A rune's card shows them as a list, not as a shape
  over time.
- **Against, not only for.** A quote can already be recorded as speaking against a rune ("I
  am good at my job" against "I am not good enough"). A belief with five quotes for it in
  spring and four against it in autumn is a belief that is changing. Nothing shows that yet.
- **Hypotheses go stale.** A guess you neither confirmed nor rejected, with no new grounds
  for months, should get quieter. Today it stays.

### 4.2 A state is not a rune

A therapy session is mostly about what lasts. A journal entry or a check-in is mostly about
today.

- "I felt flat this morning" is how a day was. It belongs in the atlas as a dated quote
  behind "flatness" if that rune exists, and it is the recurrence that matters.
- The reading prompt now says a feeling named once is still a concept. That was right for
  the short invented entries, where each thing is the point of the entry. Applied to a daily
  journal it gives 8 to 12 candidates a day.
- Today's runs put a number on it: in the long invented session, 12 to 15 of the 35 to 39
  runes rested on a single sentence.

### 4.3 Each kind of source has its own way of going wrong

| Source | How it speaks | Where it goes wrong over time |
|---|---|---|
| Therapy session | Long, two voices, about what lasts | The problems we are working on now |
| Journal | Short, one voice, about today | States become runes; many small reviews |
| Conversation with Ljós | Your turns only, often about the atlas itself | The echo described in 4.4 |
| Answer to a question | You were asked | The same echo, more mildly |
| Voice note | Rambling, transcribed | Misheard names; half-finished thoughts read as statements |
| Check-in, body signals | Numbers and a few words | Little risk: signals never become runes, by rule |
| Archive, such as old journals | Years of the past, all at once | Everything about the past looks current; hundreds of reviews in one afternoon |

### 4.4 The echo with Ljós

This is the one I would think hardest about.

- **Talking about something is not the thing happening again.** Ljós brings up what is
  prominent in the atlas. You talk about it. That makes new quotes behind the same rune, it
  now appears in one more source, and it moves towards the core of the map. It grew because
  it was discussed.
- **His words can come back as yours.** He says "that sounds like a fear of being left". You
  reply "yes, my fear of being left has been bad this week". That is your sentence, and a
  fair quote. The name is his. The guard we have catches bare agreement ("yeah"), not this.
- A therapist's wording is already kept apart: what the therapist put into words is marked
  "observed", not "stated". There is no such mark for what you said after Ljós suggested it.

### 4.5 The review

- A review per source suits a weekly session. With a journal entry and a conversation most
  days, that is ten or more small reviews a week.
- Most of what a small source brings is one more quote behind a rune you already approved.
  There is nothing to decide about it.
- What does need you: a new rune, a suggested merge or split, a suggested change, a guess.
- If reviewing becomes a chore, the realistic outcomes are a backlog or review switched off.
  Both lead to the mess we are trying to prevent, the second without anyone looking.

### 4.6 Changing the rules later

- Each time the prompts or the type guide improve, older sources were read under the old
  ones. Today you can wipe everything and add your session again. After six months you
  cannot.
- So improvements have to work forwards, and something has to bring the old runes into line
  by suggestion, one at a time, with you deciding.

## 5. What already helps

- **Grouping and the lean towards one rune** (D-185): the within-source part, and it can
  attach to runes already there.
- **Positions go behind the question**, and no lines to yourself (D-186, D-190).
- **The changes step** already has the right verbs: mark, end, rename, describe, move,
  retype, merge, delete. All as suggestions you decide.
- **Bands by number of sources**: a way to weigh a rune already exists on the map.
- **Last mentioned** is stored on every rune and line.
- **Quotes speaking against a rune** are stored.
- **Themes, patterns, tensions, blind spots**: a level above runes exists.
- **Chapters and "current, past, tentative"**: the ideas file already holds a design for
  slicing the atlas by time.
- **Soft delete, the edit log, exact retraction**: any tidying can be undone and traced.
- **Review by rune** (D-188): the review already centres on what needs a decision.

## 6. Ideas

Grouped by the problem they answer. They are options to discuss, with my leaning where I
have one.

### 6.1 Evidence first, and buds

- **A new rule of landing.** For every new thing, try in this order: a quote behind a rune
  that exists; a new rune; nothing above that without you. Make the first step easier to
  reach than it is today (6.5).
- **Buds.** A rune seen in one source is a *bud*: stored, shown small at the rim or in a
  list of its own, left out of the default view of the map and out of what Ljós treats as
  established. It becomes a full rune when it is seen again in another source, or when you
  keep it. The word is already in the ideas file.
- A bud never seen again is not deleted. It stays a quote with a name, findable by search.
- This answers "should something said once be a rune?" with "not yet", which is kinder than
  yes or no. It also means a daily journal can be read generously without flooding the map.
- My leaning: this is the most valuable single idea here. The map's rim band is half of it
  already.

### 6.2 A tidy-up pass over the whole atlas

- Every so often (after a number of sources, or monthly), one pass looks at all runes by
  name, type, description and counts, and proposes:
  - **merge**: two runes that are the same thing, also when their types differ;
  - **split**: a rune whose quotes fall into two clearly different groups;
  - **rename**: a name that no longer fits what stands behind it;
  - **retype**: an Event that has recurred, a Situation that has ended;
  - **quieten**: a rune or a guess not mentioned in a long time.
- It only proposes. You decide in a review of its own, perhaps "Six suggestions for your
  atlas". Rule 4 holds: the pipeline never changes meaning.
- It is cheap. Names, types and one-line descriptions of 300 runes are a few thousand words,
  and no transcript is sent.
- It is also how the old runes catch up when the type guide or the prompts change (4.6).
- Split is the new verb. Everything else the changes step can already do for one source.

### 6.3 Guarding against catch-alls

- **Other names should not all be magnets.** Keep every telling's name for search and for
  the review, and join by exact name only on the rune's own name and on names you gave or
  approved.
- **Anchor a rune.** Compare new things with the rune's name and description, not with
  whatever joined it most recently. That is how it works today, and it should stay so.
- **Ask more as a rune grows.** A join into a rune that already has many quotes could be
  held to a stricter test than a join into a small one.
- **Watch the big ones.** A rune that holds far more quotes than the rest is the first thing
  the tidy-up pass should look at for a split.

### 6.4 Showing change

- **A rune's line over time.** On the card: when it was said, for and against, by month.
  No judgement in words, just the shape.
- **Fading by last mention.** A rune not mentioned for a long time is drawn quieter. That is
  a matter of drawing, not of meaning, so it changes nothing in the atlas. Marking it past
  or resolved stays your decision, perhaps offered by the tidy-up pass.
- **Chapters**, as already written up in the ideas file, are the larger version of this.
- Careful with rule 17 ("nothing on screen measures attendance"): a line over time shows
  what was said and when. It must not read as how often you showed up.

### 6.5 Finding the right rune as the atlas grows

- **A shortlist per type** instead of 20 across all types, so a part about feelings is shown
  the nearest feelings.
- **People by relevance** once there are many: those named in this source, those mentioned
  recently, the nearest by name. Today every person is shown to every part.
- **Compare with more than the name.** When checking whether a new thing is an existing
  rune, show the model two or three of that rune's quotes. Short names alone are thin.
- **A cross-type check for near twins**, either at matching or in the tidy-up pass.
- **Names that sound alike** for people ("Tomas", "Thomas") offered as a "same person?"
  question, never joined silently.

### 6.6 A review that scales

- **A third review setting** between "always" and "off": *only what is new*. One more quote
  behind a rune you approved goes in without asking. A new rune, a new line, a change or a
  guess waits for you. This touches rule 18, so it is your decision.
- **A weekly review** for small sources: the week's journal entries and conversations are
  read together, grouped together, and shown once. "This week: 2 new runes, 1 change, 14
  more mentions of things you know." It also gives grouping more to work with than one
  short entry does.
- **Buds make reviews shorter by themselves**: a bud needs no decision on the day.
- Whatever goes in without asking must stay visible and undoable: a list of what was added,
  and "not this one" on any quote, as the rune card has now.

### 6.7 Conversations with Ljós

- **Mark what was prompted.** A quote that follows his suggestion, or answers a question
  about a rune he raised, is recorded as such. It still counts as yours. It does not count
  towards a rune being "seen again", and a rune that rests only on prompted quotes stays a
  bud or a guess.
- **Count occasions, not sources.** For the map's bands and for buds, a conversation about
  a fear is not a second occasion of the fear. "It happened again" and "we talked about it
  again" are different, and the kind of statement (a report of something that happened, or
  a reflection) is already recorded.
- **Let him help tidy, by asking.** "You have spoken of X and of Y. Are they the same thing
  for you?" Your answer becomes your own edit through a card, as the ideas file sketches for
  "When was this?". He never writes the atlas (rule 12).
- **Let him weigh.** He should speak of a bud as something you mentioned once, and of a core
  rune as something that keeps coming up.

### 6.8 Bringing in a lot at once

- An archive of old journals should not be 200 reviews. Read all of it, group across all of
  it, and review the result once, by rune.
- Material about the past should arrive as past: dated by what it is about, not by the day
  it was added. Statements already carry the time they are about.
- This is where chapters would earn their place.

## 7. How we would know

The scorecard measures one source at a time. To see any of this, it needs a life, not a
session.

- **An invented three months of one person**: about twelve sources of mixed kinds (two
  sessions, six journal entries, three conversations, one voice note), with planted cases:
  - a fear from the first session said in new words six weeks later;
  - a need read under two types in two sources;
  - a second person with the same first name;
  - a misheard name in a voice note;
  - a fear that eases and is spoken of as worked through;
  - an open question that gets decided;
  - something done once that happens again;
  - a conversation that only discusses an existing rune;
  - a journal entry that is only the mood of a day;
  - a broad rune that two unrelated things could wrongly join.
- **Measures:**
  - new runes per source, in order (it should fall);
  - duplicates across sources;
  - runes that swallowed two things;
  - wrongly joined people;
  - changes proposed when they should be, and not when they should not;
  - things for you to decide, per source.
- One run would cost roughly two dollars. Since you have now allowed the scorecard to print
  what was stored for invented sessions, I could see exactly what went wrong in each.

## 8. What I am unsure about

- **How big a life is.** I do not know whether a settled atlas is 80 runes or 400. The
  design above should work for either, but the default view differs a lot.
- **Whether a daily journal is the main feed.** If so, 4.2 and 6.6 matter most. If sessions
  and conversations are the main feed, 4.4 and 6.2 do.
- **How good the split suggestion can be.** Merging is easy to judge. Saying "this rune is
  really two things" from quotes is harder, and a wrong suggestion at a tender moment costs
  trust. It may need to start as a plain flag ("this one has grown very large") that you
  look at yourself.
- **Whether fading feels right.** A rune going quiet could feel like the atlas forgetting
  something that matters. It may need to be a view you switch on.

## 9. The order I would take

1. **Finish what is open**: the type guide, the confirmation runs, the merge, your own
   session again. That tells us what one real session looks like now.
2. **Build the invented three months and its measures** (section 7). It is cheap, and it
   turns this document from worries into numbers.
3. **Buds and evidence first** (6.1), with the small-source reading that goes with it.
4. **A review that scales** (6.6), since it decides whether daily use is bearable.
5. **The tidy-up pass** (6.2), with merge, rename, retype and quieten first, and split as a
   flag.
6. **Prompted quotes and occasions** for conversations (6.7).
7. **Change over time on the rune card** (6.4), then chapters.
8. **Shortlists and people at scale** (6.5), when the atlas is large enough to need it.

Steps 3 to 6 each touch a settled decision or a rule (what counts as a rune, rule 18, what
counts as evidence), so each would come to you first.

## 10. Questions for you

1. What do you expect to add, and how often? A journal entry a day? A conversation most
   days? A session a week?
2. Should something said once be on the map at all, or wait as a bud until it is seen again
   or you keep it?
3. Would you rather review every source, or only what is new, with the rest going in and
   staying undoable?
4. Does talking about something with Ljós count as it coming up again?
5. When something has not been mentioned for a long time, should it go quiet by itself, or
   stay as it is until you mark it?
6. Do you plan to bring in old material in bulk, such as past journals?
7. When Ljós notices two runes that may be one, would you like him to ask you in
   conversation, or should that stay in a review?
