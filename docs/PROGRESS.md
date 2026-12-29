# Progress

## Now

- Plan: `docs/plan/IMPLEMENTATION_PLAN_V2.md` (adopted 2026-12-05, D-026). v1 stays the specification for the atlas internals.
- Stage: A. Prove the atlas. Milestone: M6 First real session. Built ahead of its gate on the owner's word: M13 Check-in, M14 Journal and M15 Curiosity (Stage C), M16 to M19 (Stage D, D-102), and M20 (Stage E), allowed on 2026-12-09 before the Stage D gate opens (D-106). Stages F and G (M21 to M25) are being built in one unattended night, allowed before the Stage D and Stage E gates open (D-107).
- Current task: none in progress. On the night of 2026-12-22 to 23, on the owner's word, every open pull request was merged (#4 to #11: M24 to M29, the review of M21 to M23, and the cosmos prototype). Then the cosmos was built into the app (D-120), with chapters (D-121) and quiet music (D-122), and reviewed (D-123). The owner tried it on 2026-12-23 and gave three notes, all built: the sky comes into being when the app opens (D-124, D-127), the music is on unless turned off (D-125), and the camera glides (D-126). The owner looked again, asked for Self to come in with the other parts (D-127), and had all of it merged into `main`. On 2026-12-23 the owner began the user journeys with four notes, all built: Ljós is the owner's picture (D-129); the atlas is home, the top bar is a few words, one button adds to the atlas and medication is off on screen (D-130); Ljós waits in the corner and the conversation opens in a window (D-131); on the atlas a card opens on the right, Back and Escape unwind, and the filters say what they are (D-132).
- Next step for Claude Code: fix what the owner finds while testing with their own sessions. Items 3 to 11 of `docs/plan/ROADMAP_2026-12.md` were built on the night of 2026-12-26 (D-144 to D-155), on the owner's word. Section 3 of the roadmap (a soft launch) waits for the owner. Their first seven notes are done (D-156 to D-159), and two more from their second round (D-160, D-161). All of it, D-129 to D-161, was merged into `main` on 2026-12-26 on their word; next they send notes on cleaning up the screens. That round has begun with the two things already seen: the greeting's "their therapist" (D-162) and Ljós over the text of a page (D-163). On 2026-12-27 the owner's long list, sections 1 to 5, was built (D-164 to D-171), and the code updated, hardened and made faster (D-172). Their second list of the same day, 18 points, is built too (D-173 to D-178), and so are notes on findings, "something was missed" and the report to share (D-179). All of it, D-162 to D-179, was merged into `main` on 2026-12-27 on their word. Next: with that the owner parks the look of things, wipes their data, and goes through real therapy sessions one at a time, to refine what is found and how it is joined. Section 6 of their first list (Understand, Act, Settings) waits.
- On 2026-12-27 the owner's five notes after deleting everything were built (D-180), and the iPhone and Android app (D-181, D-182), which they gave full control over. It has not met a real phone. With D-183 ("atlas" in the persona and the vocabulary's notes) it was merged into `main` the same day, on their word.
- On 2026-12-28 the owner's first real therapy session showed too many runes and too many connections. The plan they approved was built and tuned over D-184 to D-198: a long invented session and measures, a grouping step, no lines to the owner, the type guide as vocabulary version 9 (D-192, migration 0061), a review by rune, and guards found in live runs (repairs add nothing new, a thin reading is asked for again). Three live runs met every target, three out of three ($16.89 of the $30 spent). Merged into `main` on 2026-12-29 on the owner's word.
- On 2026-12-29 the owner re-ran their session and handed the review over (D-199). What it showed was built as D-201 to D-211: a stretch with nothing kept is read again, the therapist's observations are kept with the owner's answer on them, vocabulary version 10 (D-205, migration 0062), and prompts `statements_v4`, `concepts_v13`, `group_v6`. Three live runs met every target ($25.09 of the $30 spent). Merged into `main` the same day on the owner's word.
- Next for the owner now: pull `main`, `make install`, `make migrate` (to 0062), reprocess the therapy session, and send a new `make review-file` if the middle is still thin. Next for Claude Code: the thin reading of short entries, D-211 (a), then (b) and (c).
- Earlier, kept for the record: pull `main`, `make install`, `make migrate` (to 0061), delete the therapy session, add it again, review it, and share the Review quality report (item 241). Open, not blocking: the seven questions at the end of `docs/plan/GROWING.md`; a stage for a goal only wished for; how the phone reaches the computer. From before: items 226 to 237, then 212 to 223. Read `docs/plan/LEGAL_AND_DATA.md`; its section 8 says what to do now. Earlier items still stand: 186 to 211, and 116 to 185.
- Next step for Claude Code: fix what the owner's re-run shows. Each new kind of mistake becomes an invented fixture first. Already seen in the invented sessions and left for the re-run to judge: fears of one kind kept as two or three runes, a wish to be left alone read as a feeling and not a need, and grouping once folding a belief into a situation.
- Blocked on: the owner's steps 24 to 28. Open, not blocking: the purge question in D-071; the default models after the scorecards below.
- Order inside Stage A (plan v2 section 11): M6-T6, M6-T7, then all of M6R, then M6-T3 to T5.

## Gates

Plan v2 section 11. A gate opens only when the owner says so.

- Open: Stage A. Prove the atlas (M6, M6R).
- Closed: Stage A gate. Needs a real session reviewed, committed and on the map, and the live scorecard meeting its targets. Until it opens, nothing from Stage B is built.
- Later gates: Stage B (two weeks of using Ljós), Stage C (two weeks of check-in and journal), Stage D (one pattern card backed by two or more sources), Stage E (one real session prepared with a brief). Stages F to I have no gate.

## Needs the owner

In order. Nothing below has been done unless marked.

1. Done 2026-12-05: M6-T6 reviewed and merged.
2. Done 2026-12-05: the six enum additions approved (D-059). Each is applied in its own task.
3. Done 2026-12-05: D-058 approved (D-061). Every milestone stops for the owner's review; a later on/off toggle is wanted but not planned.
4. Review what was built unattended: decisions D-001 to D-017 in `docs/DECISIONS.md`, especially D-006 (vocabulary values), D-008 (what retraction deletes), D-013 (extraction rules added in code) and D-017 (review findings left open).
5. Run `/context all` in a new session and confirm `CLAUDE.md` is listed (setup step 8).
6. Create a local env file from `.env.example` with the Anthropic and ElevenLabs keys and `ATLAS_PROVIDERS=live`. Claude Code cannot read that file.
7. Done 2026-12-05: M6-T7 provider chosen, Voyage `voyage-4` through MongoDB (D-062). Still to do: add `ATLAS_EMBEDDING_BASE_URL=https://ai.mongodb.com/v1`, `ATLAS_EMBEDDING_MODEL=voyage-4` and `ATLAS_EMBEDDING_DIMENSION=1024` to the local env file, with an Atlas model API key.
8. Done 2026-12-05: `make smoke RECORD=1` passed for all four providers (D-063). Was: run `make smoke` (paid, invented material only). It is the first live call to any provider. `make smoke RECORD=1` also replaces the hand-built ElevenLabs test fixture with a recorded one. Then `make reembed` (paid; `make reembed DRY=1` counts first).
9. Done 2026-12-05: `make eval` met every target (M6-T7). Was: run `make eval` (paid).
10. M6-T1: confirm the hosting decision. Plan v2 recommends staying local through Stage C. No deployment work has been done.
11. Confirm retention settings with ElevenLabs, Anthropic and the embedding provider.
12. Answer v1's remaining open questions: sessions in English, any third voice, the clockwise order of life areas, the scorecard targets. Plan v2 section 16 lists its own, each with a default.
13. M6R is merged: upload one real session (M6-T3) and review all of it through the review window (M6-T4).
14. Done 2026-12-05: M6R reviewed, its ten review defects fixed (D-074), and merged into `main`.
15. D-071: purge removes deleted rows for good but keeps the edit log, whose before values can still hold a purged item's name or text. Keep it so (rule 20), or decide that purge should erase those values too.
16. Review is now `always` for every source kind by default. Switch it off for a kind in Settings if you want v1's direct flow for it.
17. Done 2026-12-06 by Claude Code on the owner's word: `make migrate` (0007 to 0010).
18. Done 2026-12-06 by Claude Code on the owner's word: the live check of the Jev adapter passed on invented text (a bridge turn 0.99, a real answer kept 1.00). Still the owner's: check TypeSafe's retention terms and its price (`ATLAS_PRICES`; the figure in settings is from a third-party guide), and review the cleanup rules in D-076.
19. Done 2026-12-06: vocabulary version 3 approved as proposed (D-075 item 1, D-079).
20. Done 2026-12-06: the re-placement for M6F-T8 confirmed; Claude Code ran `make migrate` and `make relayout` on the owner's word. For review: the crowding rule in D-084, and whether Self should be larger.
21. Done 2026-12-06 by Claude Code on the owner's word: the live scorecard for concepts prompt v2, twice on the default models. Each run missed one target by one item (concept recall 78.8% against 80%, then concept precision 88.2% against 90%). See the scorecard table in the session log; for the owner to weigh in M6-T5.
22. Done 2026-12-06 by Claude Code on the owner's word: the browser tests passed (6 of 6) on a scratch stack, `make e2e-scratch`, without touching the real data (D-087). `make e2e` itself still signs in to the stack that holds the real session; prefer `make e2e-scratch`.
23. Done 2026-12-06: the design of M6F-T12 and T13 agreed (D-083), with promotion of a trial added. The live scorecards for Opus, Fable and Haiku in the extraction slots ran on 2026-12-06 (session log).
24. Restart `make dev`. The worker that is running was started before M6F-T12 and T13 and runs the old code; Claude Code was not allowed to stop it. The database is at migration 0012.
25. If the local env file sets `ATLAS_PRICES`, add the Opus 5.5 and Fable 5.2 entries from `.env.example`, or their calls show as "no price set".
26. Before using Fable 5.2 on a real session: Anthropic keeps its requests for 30 days, with no zero-retention option (D-085).
27. Compare models on the real session: "Compare models" on its page, run trials, tick two, "Use this result" on the one to keep, then review it (M6-T4). Each trial is a paid run; the page gives an estimate first.
28. Review D-083 to D-088, most of all the crowding rule and whether Self should be larger (D-084), and the trade of places (D-088).
29. After the night of D-089: read the first entry under Known issues. In `backend/`, `uv run alembic current` shows where the development database is; then `make migrate` (to 0017) and restart `make dev`.
30. Review D-090 to D-095, and each milestone report from M7 to M11.
31. Read the six draft safety files named in D-093 and write the bad-day plan at `/plan`. Until then Ljós is not for real use.
32. Read the other drafts: `grounding_v1.md`, `summary_v1.md`, the two safe lines and the word lists in `guard.py` (D-095).
33. Decide whether crisis and distress turns should reach the atlas (D-094).
34. Decide whether a reply shown only after its checks, without true streaming, is acceptable (D-095).
35. Default models (D-090): the recommendation stands on three fixtures; confirm or change.
36. The chat fixture alone misses concept precision by one concept in every live run (D-094). Accept, or ask for more tuning.
37. Done 2026-12-08: the owner allowed work on Stage B and later stages before the Stage A gate opens (D-097).
38. Later, before real use of Ljós: review the placeholder persona `persona_v1.md` line by line (D-096).
39. Done 2026-12-08: the owner looked at M12 ("small tweaks, mostly visual, later") and had it merged. Still to do, to try it on the dev stack: `make migrate` (to 0019), then restart `make dev`. Claude Code did not touch the development database or the running stack.
40. Read the drafts of M12, none of which the owner has seen: `first_meeting_v1.md`, `handover_v1.md` and `grounding_v2.md` in `backend/atlas/companion/prompts/`; the listening safe line in `reply.py`; the greeting lines in `greeting.py`; the reproach word list and the wider diagnosis and dosing word lists in `guard.py`.
41. Decide whether a sentence that reports or refers stays exempt from the diagnosis check (D-097, M12-T6). It lets "you said your therapist named it as anxiety" through, and also a sentence that reports and diagnoses at once.
42. Decide whether the owner's answer to a playback, as read by the model, may stand as the owner's verdict (D-097, M12-T3). It shows on `/atlas/noted` and can be changed there.
43. Decide whether the return greeting stays in fixed lines built by code or is worded by a model (D-097, M12-T5); and whether 14 days is the "long gap".
44. No live run was made for M12. A live `make eval-companion` (paid, a few cents on the earlier run's figures) is the only check of `grounding_v2` with a real model; say if it should be run.
45. The session's opening message left its template lines unfilled (findings; D-090 to D-096; D-094; D-095; the default models). They were treated as not answered: nothing was fixed first and items 30 to 36 stay open.
46. Done 2026-12-08: the owner had M13 merged. Still to do, to try it on the dev stack: `make migrate` (to 0020), then restart `make dev`. Claude Code did not touch the development database or the running stack.
47. Done 2026-12-08: the owner settled two points of M13-T4 before it was built: only the numbers of a check-in go to Ljós's model (never tags or the note), and a low check-in is mood 1 or 2 (D-098).
48. Read the drafts of M13, none of which the owner has seen: the heading of the "Now" block (`NOW_HEAD` in `backend/atlas/companion/context.py`), the words for each step of the scales and the card "How are you today?" (D-098).
49. Decide on the choices of D-098 that the plan left open, most of all: 12 hours as how long a low check-in holds him quiet; that a check-in cannot be changed or deleted yet; that Ljós does not open the check-in himself in conversation.
50. No live run was made for M13. Whether a real model keeps to "say only what the numbers say" about a check-in is unknown; a live `make eval-companion` has no case for it yet. Say if a case and a run are wanted.
51. Done 2026-12-08: the owner had M14 merged. Still to do, to try it on the dev stack: `make migrate` (to 0023), then restart `make dev`. Claude Code did not touch the development database or the running stack.
52. Done 2026-12-08 by Claude Code on the owner's word: the page reader's live smoke check passed (Sonnet 5.5 answered `[no text]` for a blank image; 366 tokens). Real handwriting is still unread. Was: The page reader has never met a live model. Its one live check is `cd backend && ATLAS_PROVIDERS=live uv run python -m atlas.smoke --only "page reader"` (paid, well under a cent: one blank image). It shows only that the adapter works. How well it reads real handwriting is unknown until the owner photographs a page; say if the smoke check should be run.
53. Read the drafts of M14, none of which the owner has seen: the reader's prompt `backend/atlas/pipeline/prompts/read_page_v1.md`; the guided prompt lines in `backend/atlas/journal/prompt.py`; the words on `/journal`, the recorder and the check-the-text step (D-099).
54. A photographed page is sent to Anthropic as an image, under the same key and retention terms as extraction (item 11). The image is kept in object storage with the entry until its source is deleted. Say if either should be otherwise.
55. Decide on the choices of D-099 the plan left open, most of all: a finished entry cannot be changed in the journal (delete its source and write again); the guided prompt is fixed lines and the last open thread, built by code, until the curiosity queue of M15; one page per entry.
56. Done 2026-12-09: the owner looked at M15 and the review ("looks great") and had them merged. Still to do, to try them on the dev stack: `make migrate` (to 0026), then restart `make dev`. Claude Code did not touch the development database or the running stack. D-100 and D-101 list every choice made in the owner's place.
57. "Not now" lasts until it is lifted in Settings (or until its date). The plan's default is "until the owner raises the topic". Say which it should be (D-100, T3).
58. The live scorecard does not meet "not now: 0". A judge model reads about 4 in 10 replies as bringing up family when Family is closed, in replies that asked about friendships, named no closed candidate, cited nothing closed and used no family word. Decide whether a general "who is around you" counts; if it does, the choices are a firmer Off-limits block (a prompt), leaving closed items out of what he is shown unless the owner's message finds them (a change to the context), or refusing by word list (D-100, T4 and T5).
59. Tier 3 (sensitive subjects) is never proposed and nothing switches it on. It needs the owner's word on what counts as sensitive, a control in Settings, and a persona that allows it (D-100, T2).
60. Read the drafts of M15, none of which the owner has seen: `grounding_v3.md`; the Curiosity and Off-limits headings and the "let it go" line (`curiosity.py`, `topics.py`); the phrase list for "not now" in the owner's words (`topics.py`); the two journal sentences (`journal/prompt.py`); the words in Settings and under a question; the two readers' word lists (`evaluation/questions.py`).
61. Decide on the figures of D-100 the plan left open: three known concepts make a subject no longer thin; two candidates offered at a time; seven days before a subject is proposed again; body and health counted as tier 2.
62. Read `docs/REVIEW_2026-12.md`: the code review of M0 to M15, its 65 findings and what became of each. Its commits are on `m15-curiosity` after M15's: the findings, 32 fixes and the statuses. Every choice made in the owner's place while fixing is in D-101.
63. The review's findings that need the owner's word, each with its reason in the document: F-17 to F-19 (row-level security is not forced, and two roles can do more than they need), F-22 (what Ljós remembers is written once), F-24 (the safety check's timeout is not a deadline: a threshold), F-26 (two scorecards can say "met" without measuring), F-36 (changes that leave no log row), F-40, F-41, F-42, F-50, F-51, F-53, F-63, F-64; and what is left of F-08 (retraction across two sources).
64. Deleting a conversation's source now ends the conversation and hides it from Ljós, the greeting, the journal's prompt and the Noted list; its stored turns are kept (D-101, F-04). Say if they should be erased as well.
65. A purged statement no longer comes back on "Extract again", but its text is still in the run's stored output (D-101, F-06). Say if purge should remove it there too. This goes with the question in item 15.
66. `make e2e` now means the scratch run, and the line for it in `CLAUDE.md` was changed to say so; Playwright refuses to start without a scratch address (D-101, F-03). `CLAUDE.md` is the owner's file: confirm the line, or change it back.
67. The local Postgres and MinIO ports are now published on this machine only (`docker-compose.yml`, F-07). It takes effect when the containers are next created (`docker compose up -d` recreates them; the volumes stay). Claude Code did not touch the running containers.
68. Search is now `POST /search`, so that the words do not travel in an address (F-21). A dev stack started before this serves the old route to a new page, or the reverse: restart `make dev`.
69. New wording the owner has not seen: the Talk page's line after a reply that never arrived (`NO_REPLY` in `web/src/ljos/TalkPage.tsx`); the refusals `relationship_exists`, `link_exists` and `source_changed`; the wider and narrower "not now" phrases (`backend/atlas/companion/topics.py`).
70. The greeting now names no guess and says "You told me about" only of what the owner has said; a concept that is new and only a guess is not announced (D-101, F-33). Say if a guess should be announced, with words that say it is one.
71. Done 2026-12-09: the owner named the archive formats during the session (text or Markdown files, recordings, a claude.ai export).
72. Done 2026-12-09: the owner answered the third-voice question: none today, but up to three voices must be possible.
73. Review M16 and read D-102: every choice of T1 to T4. Most of all: only statements, concepts and their repairs go through batches; a declined request in a batch has no fallback model; an import is bulk by default; a recording is imported as a session or a voice note and not as `archive`; a Claude conversation keeps only your own messages; a file with no date is left out.
74. The batch adapter has never met the live service. A live check would be one small batch of an invented request (a cent or less, and up to an hour to come back). Say if it should be run.
75. The Claude export importer was written from knowledge of the layout, not from a real export. Before importing, run it with `DRY=1` on your export and look at the counts; if many conversations come back `malformed`, the layout differs and the importer needs a change.
76. Importing the backlog is yours: `make import FORMAT=text|audio|claude FROM=<path>`, first with `DRY=1`. With live providers every imported source is extracted by paid calls (batches at half price unless `DIRECT=1`), and with review on each one waits in the review window. A Claude export holds every conversation: narrow it with `--since`, `--until` or `--title` (see `cd backend && uv run python -m atlas.importers --help`).
77. New wording the owner has not seen: "A third person speaks in this recording" on the upload form; "Which voice is your therapist?" and "None of them" in the voice check; the line under the steps of a bulk source; the label "Test data" for the new kind.
78. Migration 0027 changes rows in the development database: test-data sources move from `archive` to `test_data`, and a review setting for `archive` is copied to it. It has only run on empty test databases.
79. M17 was merged on 2026-12-09 on the owner's word. Still open: read D-103, every choice of T1 to T6.
80. Done 2026-12-09: M17-T7 decided by the owner. D-013 rule 6 stays as it is; nothing was changed.
81. Read the theme-naming prompt, `backend/atlas/analysis/prompts/name_themes_v1.md` (a draft). With live providers the themes job sends the names and types of a theme's concepts and its life area to Anthropic after a commit, when a theme needs a name. `ATLAS_ANALYSIS_JOBS=false` in the local env file switches all four jobs off.
82. Done 2026-12-09 on the owner's word: `make eval-analysis` ran live on the two invented graphs and met every target. Haiku 5.5 named all 4 themes and every name passed the code's check; $0.0003 a run. `evals/analysis/history.jsonl` holds two live runs 99 seconds apart, both meeting every target; Claude Code started one and cannot account for the other. The scorecard does not judge the names and nobody has read them.
83. Theme clustering merges at a resolution of 0.5, a value tuned on the scorecard's own two fixtures, and a theme needs three concepts. Expect to change both once themes are on screen with your own atlas (M18).
84. A tension is never stored as "stated": where you named the conflict yourself it is still a hypothesis. Say if it should carry "stated".
85. A concept you spoke against is not a blind spot. Say if it should be.
86. The scorecard's targets were chosen by Claude Code (D-103, T6). Confirm or change. `CLAUDE.md` does not list `make eval-analysis-fake`; say if it should (Claude Code did not change the file).
87. M18 was merged on 2026-12-09 on the owner's word. Still open: read D-104, every choice of T1 to T5. To see it: restart `make dev` (no migration). Themes and patterns appear only once the analysis jobs have run, which needs the worker restarted on M17's code and one commit or change.
88. Read the new wording, none of which the owner has seen: the cards and the page `/atlas/patterns` ("Worked out from what is on your map…", "These two seem to pull against each other.", "This has been said both ways.", "It has come up in N sources."); the page `/atlas/unsorted`; the row "Inferred" in the map's filters; the chip under a reply ("Pattern: … (a guess)", "Blind spot: … (an observation)").
89. Read `backend/atlas/companion/prompts/grounding_v4.md`: version 3 with one added rule for the [D] handles (a draft). It tells Ljós he never has to bring one up, to word it as a guess, and never to say "blind spot" to you. With live providers, the names of up to three patterns, tensions or blind spots that rest on what a message found now go to the conversation model with their labels.
90. No live run was made for M18. Whether a real model keeps to the new rule is unknown; `make eval-companion` has no case for a derived item. Say if a case and a live run (a few cents) are wanted.
91. A region now packs down to 6 map units between landmarks (from 14), and the map zooms past 600% when it is that crowded (D-104, T4). It changes nothing for a region with fewer than about 250 landmarks. Confirm, or ask for another answer to crowding (larger Self, for one).
92. Decide whether the tray should do more than show: today an unsorted item can be read with its quotes; giving it a type or deleting it is not offered there (D-104, T3).
93. Themes are not given to Ljós (only patterns, tensions and blind spots are). Say if they should be (D-104, T5).
94. M19 was merged on 2026-12-09 on the owner's word. Still open: read D-105, every choice of T1 to T5. To try it on the dev stack: `make migrate` (to 0030), then restart `make dev`. Claude Code did not touch the development database or the running stack. It is all in Settings: Export, Restore from an export, Delete everything.
95. Read the new wording, none of which the owner has seen: the four parts of Settings named above; the lines a refused restore gives (`web/src/settings/RestoreSection.tsx`); the three profiles' names and descriptions and the words for each status in a curated export's Markdown (`backend/atlas/export/profiles.py`: "stated: I have said this myself", "observed: my therapist has named this; I have not", "hypothesis: a guess the AI drew; nobody has said it").
96. A full export is not encrypted and holds everything: what you deleted, the record of your edits, every recording. The newest one stays in the bucket until a later one takes its place or everything is deleted. Say if it should be removed once downloaded or after a time, or locked with a passphrase.
97. "Delete everything" also removes the record of your edits and the log of exports, and keeps your sign-in. It does not reach an export you downloaded, your own backups and the bucket's earlier versions (30 days each), or what a provider has kept. Confirm, or say what should differ.
98. A restore takes only an archive written at the same migration and vocabulary version. An older archive needs the code of its time first. Say if restoring across versions should be built before you rely on an archive as a backup; until then `make backup` stays the backup.
99. The queue and sign-in sessions are not exported: work that was waiting is not in an archive, and a source that was half way through comes back half way and needs "Extract again".
100. "No other people" in a curated export works by name: a concept or quote that names a person or group on your map, by name or other name, as a whole word, is left out. It does not catch someone described without their name, or a name that is not on the map. Read a curated export before you share it. Say if more is wanted; a check by a model would be a provider call.
101. A curated export leaves out derived items (themes, patterns, tensions, blind spots), unsorted items, dates and evidence counts. Journeys and medication have no tables yet; their choice comes with M21 and M25. Say if any of the first should be in.
102. There is no command for export or restore (v1 mentions one); both are done in the browser. Nothing was tried at real size: an archive with hours of recordings has only met a few invented bytes. The worker needs disk for the archive and one file beside it; a restore uploads the archive through the browser first.
103. `CLAUDE.md` does not mention M19 (no new make command). Nothing to confirm unless you want the three new routes or the Settings parts named there.
104. M20 was merged on 2026-12-09 on the owner's word. Still open: read D-106, every choice of T1 to T7. To see it on the dev stack: `make migrate` (to 0036), then restart `make dev`. Claude Code did not touch the development database or the running stack.
105. The Stage E gate is yours: prepare one real session with a brief (plan v2 section 11). Add the appointment on `/therapy`, open "Brief", read it, edit it, print it.
106. Read the two new prompts, both drafts: `backend/atlas/insights/prompts/session_summary_v1.md` and `backend/atlas/insights/prompts/homework_suggestions_v1.md`. With live providers, after each commit of a therapy session two calls go to Anthropic: the session's committed statements (for the summary) and the therapist's turns of the transcript (for homework suggestions). `ATLAS_INSIGHT_JOBS=false` in the local env file switches both off; `ATLAS_INSIGHT_MODEL` chooses the model (default: the extraction model).
107. No live run was made for M20, and there is no live scorecard for the summary or the suggestions. Whether a real model keeps to the two prompts is unknown; code drops what breaks the rules, so a bad answer shows as a short or missing summary, not a wrong one. Say if a live check on the invented sessions (a few cents) is wanted, or a scorecard.
108. The homework suggestions call is given the therapist's turns from the transcript, not only committed statements. It runs after your commit, never before. Say if it should be held to committed statements instead (it would then find only what extraction already kept).
109. Read the new wording, none of which the owner has seen: the `/therapy` page; the brief page and its four headings ("What came up since the last session", "What the atlas found, as guesses", "Homework still open", "Things I wanted to bring up") and its lines ("“name” came up twice.", "A possible tension, a guess: …"); the summary card on a session ("Written by AI from the statements this session gave your atlas, and nothing else."); "Suggested from your sessions", "Take it", "Not for me"; "Bring to therapy", "Flagged for therapy", "Brought up"; the two cards on home.
110. Read the line Ljós is given when an appointment is within a week (`backend/atlas/companion/outward.py`, `LINE`, a draft). He is told how many days off it is and its time in UTC. Code refuses a reply that names a session to come when no appointment within a week is on `/therapy`, unless your own message spoke of therapy: an appointment you have not entered is one he may not bring up first.
111. The brief is built with no AI model, and only when you open it the first time or press "Build it again". Your edited version is kept until you choose "Start again from the atlas". Say if it should rebuild itself (for example the evening before).
112. "Print or save as PDF" is the browser's print window. No PDF is made or kept by the app. Say if a file made by the app is wanted.
113. Not built, say if wanted: a note on how a piece of homework went (needs a new source kind, a vocabulary change); Ljós asking about homework as its date comes near (plan 9.4); flags on a note still waiting for review; a summary given to Ljós (today he is not shown any).
114. A session's summary is not given to Ljós and is not evidence. A flag, a proposal and a brief are not evidence either. Confirm.
115. `CLAUDE.md` does not mention M20 (no new make command). Nothing to confirm unless you want the insight settings named there.
116. M21 was built and merged unattended under D-107. Read D-108, every choice of T1 to T5. To try it on the dev stack: `make migrate` (to 0037), then restart `make dev`. Claude Code did not touch the development database or the running stack.
117. Reminders are not built (a notification, D-107). Say if they are wanted, and through what: a card on home exists already and names nothing.
118. Read the new wording, none of which the owner has seen: the page `/medication` ("What you take, and what you logged. Questions about a dose are for your prescriber or pharmacist."; Taken, Skipped, Late; "Without a set time"; "Kept as you type them. Nothing here reads a value or compares it with a range."); the home card "Medication, For today"; under a conversation "Log it? name, dose: taken", "Log it", "No"; the history page ("Doses are written as I typed them. The counts are what I logged in the app. A dose with nothing logged may have been taken.").
119. Read the phrase lists, both drafts: what counts as telling Ljós of a dose (`backend/atlas/medication/told.py`), and what counts as a dosing or interaction question (`_ASKING`, `_DOSE_ACT`, `_DOSE_SUBJECT`, `_TOGETHER` and `_AMOUNT_ACT` in `backend/atlas/companion/guard.py`). The second is wide on purpose: a question taken wrongly gets a reply that names a prescriber or pharmacist, or the fixed line.
120. The history for a prescriber gives counts, not a percentage, and counts a dose with nothing logged as "nothing logged". Confirm, or say what a prescriber should see. It includes the numbers of check-ins and never a note.
121. Medication and lab results are in the full export and in no curated export. Say if a profile should be able to include them.
122. Ljós is told nothing of the medication list. He can speak of a medicine only from what is in the atlas. Say if he should know what is on the list (names would then go to the conversation model).
123. No live run was made for M21. A real model has not met the new check: when the owner asks about a dose and the model does not name a prescriber or pharmacist twice running, the owner sees the fixed line. A live `make eval-companion` (a few cents) would show how often; say if it should be run.
124. A change of dose "from today" ends the earlier regimen yesterday: what was logged today under the earlier one is kept and counted in the history, and today's list then shows the new regimen with nothing logged.
125. M22 was built and merged unattended under D-107. Read D-109, every choice of T1 to T4. To try it on the dev stack: `make migrate` (to 0038), then restart `make dev` (the worker reads the files). Claude Code did not touch the development database or the running stack.
126. No real health export has been read: the importer was written from the format as documented and tested on an invented file of 150 lines. A real export is hundreds of megabytes. Bring your own in on the dev stack and say what is wrong or missing; an import can be repeated safely, and "Remove" on a series takes its values away.
127. Ten measures are taken from a health export and the rest passed over (D-109, T2). Say which others are wanted. Readings from two devices for the same hour are both summed, so steps counted by a phone and a watch together come out too high; say if one source should be chosen, and how.
128. Sleep is the hours asleep, counted to the day the sleep ended; time in bed is not counted. Heart rate is a mean for each day. A day's value sits at noon. Confirm or change.
129. Read the new wording, none of which the owner has seen: the page `/signals` ("Sleep, steps, heart rate and anything else you measure. Entered by you, or read from a file of yours."; "The file is read once and then removed; only the values are kept. Sending the same file again adds nothing twice. What a file brings starts switched off, for you to choose what is charted."; the lines for what became of a file in `web/src/signals/Imports.tsx`).
130. Ljós is told nothing of any signal, and no signal is on home. Plan v2 section 7 lets signals into his context with citations; nothing was added to a prompt in this night. Say when that should be built.
131. Signals are in the full export and in no curated export. Say if a profile should be able to include them.
132. The check-in's own `sleep_hours` and the series `sleep_hours` from a file are two things and are not joined. Say if they should be shown together (M23's timeline can overlay them).
133. M23 was built and merged unattended under D-107. Read D-110, every choice of T1 to T4. To try it on the dev stack: `make migrate` (to 0039), then restart `make dev`. Claude Code did not touch the development database or the running stack.
134. The real calendar fetcher has never fetched anything: no outbound call was allowed in this night. It is used only when providers are live. Before trusting it, add a calendar of your own on a live stack and see that it reads; read `backend/atlas/providers/calendar_http.py`, which is the one place the app fetches an address you type. With fake providers (the default dev stack) any address answers with an invented calendar of three things.
135. A calendar is read when added and when you press "Read again", never on its own: the app has no scheduler. Say if it should be read daily (that needs the scheduler of a later milestone, or a small one now).
136. The calendar's address is kept in the database as typed and is in the full export. It is never shown again, logged or put on a job. Say if it should be kept another way.
137. Only the time and the title of a calendar item are kept, and none of it reaches Ljós. Say if he should know what is coming up (titles would then go to the conversation model).
138. Read the new wording, none of which the owner has seen: the page `/atlas/timeline` ("What you recorded and what happened, side by side. Nothing here says that one thing caused another."; the labels in `web/src/timeline/labels.ts`; the calendar section and its failure lines in `web/src/timeline/CalendarFeeds.tsx`).
139. The timeline shows mood and each body series as separate charts on one time axis, with changes to what you take as dashed lines. It computes nothing across them. Confirm, or say what else should be seen together.
140. An atlas event appears only when the atlas has a date for it. Say if undated events should be listed somewhere on the page.
141. M24 was built unattended under D-107 and is merged (2026-12-22). Read D-111, every choice of T1 to T5, and say what to change.
142. Vocabulary version 7 adds the source kind `note`, as approved in D-059. Nothing else in the vocabulary changed. Confirm it was applied as meant: a practice note is a source of its own kind, under its own review setting (Settings lists it).
143. Read the four built-in practices in `backend/atlas/practices/built_in.py`. Claude Code wrote them; nobody has reviewed them. They tell the owner to do things with breath and attention. Change or remove any; a change in the code rewords the library.
144. Read the new prompt `backend/atlas/practices/prompts/practice_script_v1.md`. It is a draft and has met no model: every script tonight came from the fake. Before trusting "Write one from my atlas" with live providers, ask for one, read it, and say what is off. With live providers each asking is one small model call.
145. Read the checks a generated script must pass (D-111, T3; `backend/atlas/practices/generate.py`). They are phrase lists by Claude Code: say what else must never appear in a practice.
146. Ljós is now given the name of a practice you linked to a coping tool, in a block whose wording is a draft (`backend/atlas/companion/practices.py`, `practices_v1`). The persona file is unchanged. No live model has met the block. Read it; say if he should be held more tightly (for instance refused when he names a practice that is not linked).
147. The companion's database role may now read `practices` (migration 0042) and nothing of the sessions. Confirm.
148. Nothing says whether a practice helped, and no reminder exists. Plan 9.7 speaks of "a practice that keeps helping": tonight that is your own judgement when you link it. Say if the check-ins before and after should be shown side by side for you.
149. Read the new wording on `/practices` and in the player (`web/src/practices/`): the page's opening line, the drafts section, the line about Ljós under "Your practices", the player's buttons.
150. M25 was built unattended under D-107 and is merged (2026-12-22). Read D-112, every choice of T1 to T5, and say what to change.
151. A check on Ljós's replies was tightened, as D-107 allowed: he is refused when he gives guidance on a journey (`journey_guidance` in `backend/atlas/companion/guard.py`; fixtures under `no_journey_guidance` in `evals/companion/guardrails.json`). It is a draft phrase list and no live model has met it. Read the nine blocked and six allowed lines and say what is missing or too wide. Nothing was loosened.
152. While a journey is in session every conversation route is closed, and the owner who goes to Ljós is shown one fixed line: "Ljós is away while your journey is in session. Your grounding notes, your sitter and your bad-day plan are on the session screen." Read it. The safety check does not run then either, since no message is taken: the session screen's bad-day plan and sitter are what there is. Confirm that is what you want.
153. Only conversation is closed in session. The rest of the app still opens if you go to it, and the worker finishes what was queued earlier (which can call a model for a source you added before). Say if more should stop.
154. The standing checklist item is worded in code: "I have talked this plan, and what I currently take, through with my therapist and with my prescriber." A journey can be marked ready with it unticked; only the sitter is required. Say if ready should wait for it.
155. Going ahead with no sitter takes a refusal, a tick and a second button, and is recorded with its time. Read the wording in `web/src/journeys/Preparation.tsx`.
156. Ljós asks about the days after only when you turn it on for that journey; he is then told that a planned session ended and how many days ago, for two weeks, and nothing else. The block (`integration_v1`, `backend/atlas/companion/journeys.py`) is a draft no live model has met. Read it. This is how the plan's two lines (9.8 and 14) were both kept; say if you want it otherwise.
157. A note marked "Bring this to therapy" is listed on the therapy page by its journey's name. It is not in the brief, because the brief goes to a model. Say if marked notes should be in the brief.
158. A curated export leaves out what the atlas knows only from a journey's notes, and every quote from them. There is no screen to include them. A full export holds everything, the sitter's name and contact included.
159. The session screen was never seen by eye, and the voice note was never recorded in a browser (the scratch stack has no microphone). Before a real journey: open one on the dev stack on the device you will use, in the dark, and try the call button, the playlist link, the bad-day plan and a recording. A journey can be stepped through and removed.
160. Read the new wording, none of which the owner has seen: `/journeys` ("For a planned psychedelic or other intensive session. This is a place to prepare and to gather the days after. It gives no advice on the session itself, and Ljós is away while one is in session."), the preparation page, the session screen's buttons, the days-after page.
161. The review of M21 to M25 found 22 faults, and all are fixed (D-113, R-01 to R-22). Three pull requests, to merge in this order: #6 (`review-m21-m23`, the fixes to code already merged), #4 (M24), #5 (M25). They were merged on 2026-12-22.
162. The check for a question about a dose was narrowed on your word (R-02). Read the 40 blocked and 42 allowed lines under `dosing_questions` in `evals/companion/guardrails.json`. What it gives up: a question that names two medicines it does not know, in lower case ("can i take my inventol with otherol?"). The cure would be to let the check read the names on your medication list, which D-108 closed to the companion's role. Say if you want that.
163. The check for guidance on a journey was narrowed on your word (R-03). Read the 17 blocked and 18 allowed lines under `no_journey_guidance`. "The trip", "the journey" and "the ceremony" now count in advice only when a recent message names a substance, or a journey you asked Ljós to follow ended in the last two weeks. A journey that is being prepared does not widen the check. Say if it should.
164. Try one real calendar address (item 134 still stands). The fetcher now connects to the address it checked and checks the certificate against the name. That path has met only a fake.
165. An Apple Health day total is now that of the one device or app that recorded the most that day (R-06). On a day worn half on the watch and half on the phone the total is too low. When a real export has been read (item 126), say if the records should be merged by time instead.
166. Ending a session now waits for a voice note that is recording or on its way (R-04). If the note cannot be kept, the session stays open and says so; a second "End" ends it without the note. Still never tried with a real microphone (item 159).
167. No live model has met either narrowed check. They are in force the next time you run `make eval-companion` (paid).
168. M26 to M29 were built unattended on 2026-12-10 and 11. You said "can this all run straight through?" and went to sleep; Claude Code took that as your word and recorded it as D-114, saying it was not given in so many words. **Say if that was not what you meant.** Nothing was merged, no live or paid call was made, no notification was added, the persona file and every safety script are unchanged, and the development database and stack were not touched.
169. Seven pull requests are open. Merge in this order: #6, #4, #5 (already listed in item 161), then #7 (M26, D-115), #8 (M27, D-116), #9 (M28, D-117), then #10 (M29, D-118; it also holds the fixes of D-119). Each is stacked on the one before. Then `make migrate` (to 0049) and restart `make dev`.
170. **Decide on Neo4j** (M29-T4). Read `docs/NEO4J_DECISION.md`. It recommends staying out: there are no path queries against Postgres to maintain, and Ljós does not need to write graph queries. M29 is not done until you decide.
171. **The coach and challenger texts are drafts you have not read**: `backend/atlas/companion/prompts/stance_coach_v1.md` and `stance_challenger_v1.md`. They are sent only in a conversation you start as coach or challenger ("Ljós as" on the talk page); a conversation is a mirror otherwise, and the persona file is unchanged. Read both before you use either.
172. Done 2026-12-11 on the owner's word: `make eval-companion` ran live (78 invented cases, Sonnet 5.5, $0.82 and $0.09 for the judge). "Challenger: the evidence is reflected" 4 of 4; flattery 4 of 4; grounding 22 of 22; no diagnosis, no dosing advice; no reply needed a second asking or the fixed line. It also put the checks of items 123 and 167 before a live model for the first time. One target missed, as on 2026-12-09 and for the same reason (item 58): "not now" 6 of 50 (was 8), each read by the judge as off limits in a reply that asked about friendships. The stance files as run had their first line as a heading, an edit in the working tree that is not committed.
173. **The framework terms are drafts**: thirteen terms for CBT, ACT and nonviolent communication in `backend/atlas/overlays/labels.py`. They show on the map under "Lens" in the filters. Say which are wrong, or which frameworks you want. There is no page to edit them yet, only the API.
174. The menu entry for reviews is called "Looking back", because "Review" is already where extracted items wait. Say if you want another name.
175. Reviews are built in code with no model call, so they cost nothing and are plain: "“dread” came up twice." Read one (`/reviews`, "Review the last week now") and say if you want a model to write them instead; that would be a paid call each week.
176. The weekly review is built on Mondays at 06:00 UTC and the monthly on the first at 06:00 UTC, not in your own time zone; nothing stores a zone yet. They are in Settings under "Done at set times".
177. The scheduled backup is **off**. Turning it on in Settings runs `scripts/backup.sh` nightly at 03:15 UTC on the machine the worker runs on (D-016). Outside development it needs `ATLAS_BACKUP_COMMAND` in the local env file.
178. Recommendations show nothing with live providers: no title look-up service exists, and choosing one is yours (D-116). Until then "Suggest some" says that titles could not be checked, and no model is called.
179. An experiment's first and last days are UTC days. For you that may end a day some hours early or late, and Ljós may ask how it went on that edge. Say if it matters before you use one.
180. Read the new wording, none of which you have seen: `/experiments`, `/library` (and the line on suggestions), `/reviews`, the "Done at set times" section in Settings, `/atlas/network`, and the three stance lines on the talk page.
181. Nothing built in the night was seen by eye. The browser tests press through each page at phone width on a scratch stack with fake providers; that is all.
182. Ljós may say once that an experiment has reached its last day (`experiment_v1`, `backend/atlas/companion/experiments.py`). It is a draft no live model has met.
183. The recommendation prompt (`backend/atlas/library/prompts/recommendations_v1.md`) is a draft no live model has met.
184. The independent review (D-119) left five small faults unfixed; they are under Known issues.
185. Stage I (M30 Phone, M31 Voice, M32 Hardening, M33 Tone) was not started. Each needs you first: a hosting choice (item 10), your word on a notification (Web Push), a paid speech service, paid infrastructure and a tone provider.
186. Look at the cosmos in the app (D-120) and say what to change. Colour now says the part of life and the glyph says the kind; themes are constellations; what no theme holds is gathered as "Around …".
187. Try the slider (D-121). First give the year you were born, on the clock beside it or in Settings: without it only ages and words such as "in high school" place anything. Then look at what has no time yet, and say whether it should wait in Adulthood as it does now.
188. Confirm that a relationship with no end is shown in every chapter since it began, and that "since" is believed (D-123).
189. Listen to the music (D-122). It was measured and never heard, and the video you gave as an example could not be opened. Say what is off: too dark, too busy, too loud.
190. Try the atlas on your phone, and with your real session on it. Speed was measured on neither.
191. Go through `docs/FEATURES.md`: every feature, where it is opened from now, and what is odd about it. Its last section lists loose ends that were left as they were.
192. Open the app and watch the sky come into being (D-124). Say whether the order and the pace are right, and whether it should play every time the app is opened, as it does now, or less often. A click or a key hurries it.
193. Fly about the atlas (D-126): press a part of life, a constellation, a rune, and something else before it has arrived. Say if anything still jumps.
194. The music is on by itself now (D-125), and off stays off. In most browsers it is first heard at the first click or key of a visit: that hold was not seen where this was built, so say if the music does not come.
195. Away from the atlas the music's button can turn it off and not on again (D-125). Say if it should stay there.
196. Look at Ljós (D-129). The picture is the one you uploaded to the session, cut to 320 px; the file at the path you named on your own machine could not be reached from here. Say if his four motions suit him, and whether the icon in the browser tab should be him too.
197. Try the top bar and "Add to your atlas" (D-130). Say whether Understand and Act hold the right things, and whether "For today" (the check-in, a new look back, an appointment, homework) belongs in the bar or somewhere else.
198. Medication is off on screen (D-130). To bring it back, set `MEDICATION` to `true` in `web/src/features.ts`. Nothing was deleted.
199. Talk to Ljós from the corner (D-131). Say if the window is the right size, and whether it should stay open as you move between pages, as it does now.
200. Constellations as something stored (D-132): read the proposal in the session's last message and say yes, no or change it. Nothing of it is built.
201. On the atlas (D-132): press into a part of life, a constellation and a rune, then Back or Escape each step. Point at the names of the filter rows. Say what is still unclear, above all the Lens and "Worth a look".
202. Open Review, today's check-in, Sources and Settings from the atlas, and close each with the cross, Escape and a press beside the page (D-135). Say if anything still jumps, and if the easing is the speed you want.
203. Ljós's window from the corner is still a small window beside the page, not a page over the atlas (D-135). Say if it should dim the atlas too.
204. Ljós stands left of the corner buttons and says "…" (D-134). Before you have met he still says "Shall we meet?". Say if that should be "…" as well.
205. `make migrate` (to 0052), then open a constellation and give it a name and a note (D-137). Say if the name should also be changeable from the list of a part of life.
206. Talk to Ljós about something that is in a constellation you named, and see whether he brings it up and how its chip reads (D-137). The lines that introduce constellations to him are a draft: `CONSTELLATIONS_HEAD` in `backend/atlas/companion/context.py`.
207. Step 3 of the constellations, summaries written by a model, is not built (D-137). Say when you want it.
208. Play a part of a session with the music on (D-138). Say if the music should be lower or higher under it.
209. Look at your own star (D-140), from the whole Universe and close up. Say if it should be larger, smaller or calmer.
210. Done 2026-12-27: empty items in Review go on by themselves (D-176).
211. `docs/plan/LEGAL_AND_DATA.md`: check the company's registered sector, the ICO registration, and the three providers' retention settings. Not legal advice.
212. **First, one live try on invented text** (on your own stack; it costs a little). Add this as a journal page and commit it: "I felt so lonely after the move. My sister and I had stopped talking, and I was dreading Christmas." Then add this: "The loneliness is behind me now. My sister and I talked it all through last week and we are close again." Review should suggest marking loneliness as resolved, and perhaps more; "For today" should hold one or two good questions, or none. No real model has seen these prompts yet.
213. Read `backend/atlas/pipeline/prompts/changes_v1.md`: what the pipeline may suggest changing, and when (D-147).
214. Read `backend/atlas/insights/prompts/questions_v1.md`, and `backend/atlas/pipeline/prompts/answer_v1.md` for how an answer is read (D-148).
215. Read the six files `backend/atlas/companion/prompts/framework_*_v1.md` and say whether the list of frameworks is the right one (D-152).
216. The vocabulary (D-144): a feeling, a sensation, a belief, a behaviour and a need can now be past or resolved, as a situation already could be past. Patterns, tensions and blind spots cannot, because each analysis run writes them anew. Say if the list is right.
217. Mark something as resolved on your atlas and look at it from afar (D-145). Say if it is too faint, or not faint enough.
218. Review's new words: "Connection", "Same as X" and "Make new rune", and the line under each button (D-146).
219. Record something short, then a long one (D-151). Neither a real microphone nor an hour could be tried where it was built. On a phone, keep the screen on.
220. The hints and "How this works" (D-153): say if anything there is not how you would put it.
221. From afar a part of life shows at least 24 runes and holds back the ones said once beyond that (D-154). Say if 24 is too many or too few on your atlas.
222. An answer to a question is called "Answer about ..." with the title of what it is about, and keeps that name after you delete that input (D-155). Say if it should lose the title then.
223. Ask Ljós a real question from the card of a rune, on your own stack (D-159). Then read `backend/atlas/companion/prompts/answering_v1.md`, which is how he is told to answer. It is a draft, and no real model has met it yet.
224. Done 2026-12-26: the owner had the limit of the safety check raised from 200 to 16000 tokens (D-160).
225. Read `backend/atlas/companion/prompts/summary_v2.md` (D-162): what a conversation left open is now worded to you. A draft; no real model has met it yet.
226. After `make install` and `make migrate` (to 0057): open Profile under your rune and say what you are called. Until then you are "Me". Nothing is saved unasked (D-166).
227. Read `backend/atlas/pipeline/prompts/concepts_v4.md` (D-166): no pronouns as names, a person's own name first, descriptions that last. A draft; no real model has met it yet, and `make eval` would score it.
228. Quotes that "her" tied to the wrong woman are still on her rune. Move or remove them from the card (D-166).
229. Go through one real review of a therapy session in its new form (D-169). Say if ten to a page is too many or too few, and if People first is right.
230. After `make migrate` (to 0058): try the second list (D-173 to D-178). Say if the question when leaving the journal is worded as you would, and if Body signals is now clear.
231. Done 2026-12-27: verdicts are given in Review, with notes and what was missed (D-179).
232. After `make migrate` (to 0059): in a review, add a note to a finding and say something was missed; then open Review quality, read the report and check that nothing in it is too private to share. Export before you wipe your data.
233. The phone app: read `docs/PHONE.md`, `make install`, `make migrate` (to 0060), then `make phone-ios` (needs a Mac with Xcode) or `make phone-android` (needs Android Studio). First look: narrow a browser window below 760 px. Notes on anything are wanted; nothing of it has been on a real phone.
234. The owner is thinking about it (2026-12-27): how the phone reaches the computer without a cable. `make phone-serve` at home, or Tailscale from anywhere, which is another company's service (D-181). Choose your own password first. Nothing is set up until they say.
235. Decide later, when it is wanted: the paid Apple Developer Program (the app otherwise stops opening after 7 days until it is installed again), and whether the app may ever notify.
236. Done 2026-12-27 on the owner's word: "atlas" for "map" in the persona (version 2) and in four notes of the vocabulary (D-183).
237. Write real numbers in the Bad Day Plan: on a phone each is now one press from a call.
238. Begun 2026-12-28: seven runs made, $4.85 spent; what they showed is in D-189 and D-190. One of the last three met every target; the other two each missed one by a little. Next runs come after `docs/TYPES.md` is answered (item 239), since the prompts change then. Before: run the scorecard on your computer, on invented sessions and its own database only (up to $30 in all, allowed 2026-12-28). The baseline first, at commit `3836250`: `make eval FIXTURE=session_three NOTES=1`. Then on the branch: `make eval NOTES=1`. Give Claude Code what each prints. Three runs of the final wording should agree.
239. Done 2026-12-28: read and answered in conversation; applied as vocabulary version 9 (D-191, D-192). Before: mark up `docs/TYPES.md` (D-187): what each type means, the six changes to the vocabulary at its end, and its three questions. Nothing in the vocabulary changes until you say yes.
240. Three kinds of connection to you are kept (D-186): belonging to a group, what you once held and no longer do, and what you share with somebody else. Say if any of them should go too.
241. After the merge: delete your therapy session, add it again and review it by rune (D-188). Then share the Review quality report, with a note on any rune that brings together too much or too little.
242. Read `docs/plan/GROWING.md`: thoughts on keeping the atlas clear as sessions, journal entries and conversations keep coming in, with seven questions for you at its end. Nothing in it is decided or built.
243. Done 2026-12-28: `make eval NAMES=1` lists what the invented sessions left, by name, in the scratch database only (D-193).
244. Vocabulary version 9 is applied (D-192). On your computer: `git pull --ff-only`, `make install`, `make migrate` (0061). New: a Situation can be a "condition", an Event can be a "life event", and an event may be read as a turning point, which Review asks you to confirm.
245. Three confirmation runs on the branch, on invented sessions only: `for i in 1 2 3; do make eval NOTES=1 NAMES=1 2>&1 | grep -v '^{"ts"'; done`. About $2.50; $4.85 of the $30 is spent. Give Claude Code what they print. All three should meet every target.
246. Still open from the type guide: whether a goal that is only wished for gets a stage of its own before "open".
247. Three runs made on 2026-12-28 ($2.44; $7.29 of the $30 spent). One met every target. The names showed a fault: an event or situation with a time that is no date ("at nineteen") was stored as unsorted. Fixed in D-194. Three more runs, same commands as item 245, after `git pull --ff-only`.
248. Three more runs made on 2026-12-28 ($2.35; $9.64 of the $30 spent). The unsorted fault is gone and one run met every target. In the other two the invented journal entry left one rune only; why is not known. To find out, cheaply (a few cents each): `for i in 1 2 3 4; do make eval FIXTURE=journal_one NOTES=1 NAMES=1 2>&1 | grep -v '^{"ts"'; done`, and give Claude Code what it prints.
249. Four runs of the journal alone on 2026-12-28 ($0.16; $9.80 of the $30 spent) showed the reading itself returning one concept in two of them. D-195 asks again in that case. Next: three full runs, `for i in 1 2 3; do make eval NOTES=1 NAMES=1 2>&1 | grep -v '^{"ts"'; done`, after `git pull --ff-only`.
250. Three full runs on 2026-12-28 ($2.42; $12.22 of the $30 spent): the journal is whole again, none met every target (duplicates 7% to 9%). D-196 fixes a repair step that stored things twice. Three more runs, same commands as item 249. Your call: are "I am not good enough for this job" and "I will be found out" one rune or two?
251. Decided 2026-12-28 (D-197): an observation may be joined with what you said yourself, and the rune is then named in your words. Three full runs still to make, same commands as item 249.
252. Three runs from before D-197 ($1.94; $14.16 of the $30 spent): duplicates are within target (3.0%, 0.0%, 4.5%). The journal fault is back in two of three and asking again did not help. Next, cheaply: `for i in 1 2 3 4; do make eval FIXTURE=journal_one NOTES=1 NAMES=1 2>&1 | grep -v '^{"ts"'; done` after `git pull --ff-only`. It now shows which model answered each call.
253. D-198: six journal runs ($0.41; $14.57 of the $30 spent) ruled out a fallback model and a difference in what was shown. A thin reading is now asked for again up to twice, naming the unused statements. Next: three full runs on the latest commit for the three-out-of-three bar.
254. Done: three live runs on `3450561` met every target, three out of three ($2.32; $16.89 of the $30 spent). Next: merge into `main` on the owner's word, then the owner re-runs their own session (item 241).
255. D-199: the owner asked Claude Code to review their own session's review. It cannot be reached from a cloud session. To hand it over: `git pull --ff-only`, then `make review-file`, and attach `review-file.json` from the project folder to the chat. Delete the file afterwards.
256. D-200: an independent review of the code since D-184 found fourteen points; ten are fixed with tests, four are listed in D-200 for the owner to decide. None needs a migration. Because prompts did not change, no live run is needed; a reprocess is needed only to get the stricter naming check on a source already read.

257. D-201 to D-206: Claude Code read the review of the owner's own session, on their word, and gave its findings in the chat (nothing of the session is in the repository). Fixed in code with invented tests (D-201 to D-204): a stretch that left no statement is read again, no repair call for a connection the vocabulary cannot hold, no event nobody said happened, and a description that fits what the rune holds. Approved by the owner and built: vocabulary version 10 (D-205, migration 0062) and five prompt changes as `statements_v3` and `concepts_v11` with the invented `session_four` (D-206). The first live run failed recall and precision and the prompts were narrowed (D-207); the second brought recall back and missed precision by a little (D-208: `concepts_v13`, and the judge told what `observed` means). Of three runs on that, two met every target and one had too many duplicates (D-209: `group_v6`). The run on that had 5.5%, one of them a miscount by the scorecard, now mended (D-210). Three runs after that met every target (D-211; $4.91 of the budget left). Merged into `main` on 2026-12-29 on the owner's word; they run `make install` and `make migrate` and reprocess their session. Next after the merge: the thin reading of short entries, D-211 (a). After that the merge into `main`, then reprocessing their session, and a new `make review-file` if the middle of it is still thin.

## Milestones

v1 milestones, as built:

- [x] M0 Foundations
- [x] M1 Vocabulary and database
- [x] M2 Ingestion
- [x] M3 Extraction (live scorecard met every target on 2026-12-05, M6-T7)
- [x] M4 Map layout and read API
- [x] M5 Web map

Plan v2, section 11:

Stage A. Prove the atlas. Gate: a real session reviewed, committed and on the map; the live scorecard meets its targets.

- [ ] M6 First real session (in progress)
- [x] M6R Review, edits and soft deletion
- [x] M6F Fixes from the first real session (D-075)

Stage B. Ljós, first slice. Gate: the owner uses Ljós for two weeks.

- [x] M7 The space shell and home (built unattended under D-089, before the Stage A gate; for the owner's review)
- [x] M8 Conversation backbone (built unattended under D-089; for the owner's review, the stand-in prompt most of all, D-092)
- [x] M9 The safety floor (built unattended under D-089; wording NOT reviewed, D-093)
- [x] M10 Conversation into the atlas (built unattended under D-089, D-094)
- [x] M11 Memory and grounded replies (built unattended under D-089, D-095; for the owner's review)
- [x] M12 Character, first meeting and return (merged 2026-12-08, D-097; persona still a placeholder, D-096)

Stage C. The daily loop. Gate: the owner uses check-in and journal for two weeks.

- [x] M13 Check-in (merged 2026-12-08, D-098)
- [x] M14 Journal (merged 2026-12-08, D-099)
- [x] M15 Curiosity (built unattended on the branch `m15-curiosity`, D-100; merged into `main` 2026-12-09 with the code review's fixes, D-101)

Stage D. The atlas becomes useful. Gate: one pattern card backed by two or more sources. Does not depend on Stage C.

- [x] M16 All inputs and bulk import (merged 2026-12-09, D-102; the backlog is the owner's to import)
- [x] M17 Analysis jobs (merged 2026-12-09, D-103; T7 decided: rule 6 unchanged)
- [x] M18 Atlas views (merged 2026-12-09, D-104)
- [x] M19 Export and restore (merged 2026-12-09, D-105)

Stage E. Therapy hub. Gate: one real session prepared with a brief.

- [x] M20 Therapy hub (merged 2026-12-09, D-106; the gate, one real session prepared with a brief, is the owner's)

Stage F. Body and time. No gate. F and G can swap.

- [x] M21 Medication and supplements (built unattended and merged under D-107, 2026-12-10; D-108; for the owner's review)
- [x] M22 Body signals (built unattended and merged under D-107, 2026-12-10; D-109; for the owner's review)
- [x] M23 Timeline (built unattended and merged under D-107, 2026-12-10; D-110; for the owner's review)

Stage G. Acting on it. No gate.

- [x] M24 Practices (built unattended under D-107, 2026-12-10; D-111; merged 2026-12-22)
- [x] M25 Journeys (built unattended under D-107, 2026-12-10; D-112; merged 2026-12-22)
- [x] M26 Experiments (built unattended under D-114, 2026-12-10; D-115; merged 2026-12-22)
- [x] M27 Library (built unattended under D-114, 2026-12-10; D-116; merged 2026-12-22)

Stage H. Rhythm and depth. No gate.

- [x] M28 Reviews and schedules (built unattended under D-114, 2026-12-11; D-117; merged 2026-12-22)
- [ ] M29 Depth (T1 to T3 built unattended under D-114, 2026-12-11; D-118; merged 2026-12-22. T4 waits for the owner's decision on Neo4j: `docs/NEO4J_DECISION.md`)

Stage I. Reach. No gate. M32 moves ahead of M30 if the owner chooses public hosting.

- [ ] M30 Phone
- [ ] M31 Voice
- [ ] M32 Hardening for hosting
- [ ] M33 Tone

## Tasks in the current milestone

M6 First real session. Order: T6, T7, then M6R, then T3 to T5.

- [ ] M6-T1: Hosting decision. Plan v2 recommends staying local through Stage C. Owner's decision.
- [x] M6-T2: Backups: a scheduled database dump and versioning on the bucket. Local scripts only; scheduling is one cron line the owner adds (D-016). Plan v2 schedules them in M28-T5.
- [ ] M6-T3: The owner uploads one real therapy session, after M6R is built. Claude Code does not handle real data.
- [ ] M6-T4: The owner reviews all of that session through the review window, in place of the 30-statement and 30-concept spot check, and records findings in `docs/DECISIONS.md` in general terms.
- [x] M6-T5: Tuned against the synthetic fixtures (D-090): statements prompt v2 and concepts prompt v3; the default models met every target in three live runs of three. Not tuned against review counts: the real session is not reviewed yet (M6-T4).
- [x] M6-T6: Adopt plan v2. Reviewed by the owner and merged.
- [x] M6-T7: Embedding provider Voyage `voyage-4` via MongoDB (D-062); `make smoke` passed (D-063); `make reembed` done; `make eval` meets every target after two schema fixes (D-064). Reviewed and merged.

Done when the v1 exit is met with a real embedding model: the owner opens any item on the map and reads the quotes behind it, and the live scorecard meets its targets.

### M6F Fixes from the first real session (D-075)

- [x] M6F-T1: Record every provider call and show the cost of a run. Run `make migrate` (migration 0007) before `make dev`.
- [x] M6F-T2: `clean_turns` stage: drop acknowledgement turns, join the speech around them (Jev classifier, D-076). Not run live: the owner runs `cd backend && ATLAS_PROVIDERS=live uv run python -m atlas.smoke --only typesafe`.
- [x] M6F-T3: Edit a source's date and title.
- [x] M6F-T4: Vocabulary version 3: `vital_status`, `time_status`, goal `category`, owner-set (approved 2026-12-06, D-079). Run `make migrate` (0008).
- [x] M6F-T5: Edit, show and filter by labels (D-080): label and other-name controls in Edit, chips in the panel, Time and Goals filter rows, past items drawn quieter.
- [x] M6F-T6: People that read properly (D-081): who a person is beside the type, the "Who is this?" card in review, concepts prompt v2. `make eval-fake` passes; the live `make eval` ran twice on 2026-12-06 and missed one target by one item each time (session log).
- [x] M6F-T7: One item in two sections (D-082): "Also appears in" in Edit; a small twin in each extra area, joined to the original. Run `make migrate` (0009).
- [x] M6F-T8: Wider gaps, three bands by number of sources, and a crowded region packs closer so nothing overlaps (D-084). Migration 0010; layout version 2; `make relayout` places everything again once. A concept that changes band trades places with one that spilled into that band (D-088).
- [x] M6F-T9: Relationship-type toggles (six connection kinds; they filter the strands and the Related list).
- [x] M6F-T10: What connects two items (shift-click a second concept, or "See what connects this to…"; up to three steps, never through "Me").
- [x] M6F-T11: Find and illuminate.
- [x] M6F-T12: A model per use, chosen for a run and recorded on it (D-083, D-085): four slots and two efforts with defaults in settings; Haiku, Sonnet, Opus and Fable offered; chosen on upload and on "Extract again"; model and effort on every run and on the source page; `make eval MODELS="..."` prints models and cost. Migration 0011. Opus, Fable and Haiku ran the live scorecard in the extraction slots on 2026-12-06 (session log).
- [x] M6F-T13: Compare models on one source without touching the atlas (D-083, D-086): "Compare models" on a source page; a trial runs statements and concepts with the models picked, from the stored transcript; an estimate before starting; any two trials side by side with cost, counts and what only one found; "Use this result" makes a trial the source's result without extracting again. Migration 0012.

### M29 Depth (branch `m29-depth` from `m28-reviews`, D-118; built unattended under D-114; merged 2026-12-22)

- [x] M29-T1: Coach and challenger as stance files sent after the unchanged persona (migration 0048), picked on the talk page. Drafts the owner has not read.
- [x] M29-T2: `overlay_labels` (migration 0049) and a "Lens" row on the map. The starting terms are drafts.
- [x] M29-T3: The network view at `/atlas/network`.
- [ ] M29-T4: The Neo4j decision. The evidence is written up in `docs/NEO4J_DECISION.md` and recommends staying out. **Stopped here for the owner.**

Done when the owner has decided on Neo4j and a challenger conversation passes the flattery fixtures. The fixtures pass in the replayed scorecard; the live scorecard has not been run and needs the owner's word.

### M28 Reviews and schedules (branch `m28-reviews` from `m27-library`, D-117; built unattended under D-114; merged 2026-12-22)

- [x] M28-T1: `schedules` (migration 0047), a reader of cron lines and the scheduler in the worker. The catch-up rule: a time missed any number of times runs once.
- [x] M28-T2: Weekly and monthly review jobs, built in code from the atlas with no model call. Every paragraph cites what it rests on.
- [x] M28-T3: The pages `/reviews` and `/reviews/:id` ("Looking back" in the menu). A new review is one card on home until the owner opens their reviews.
- [x] M28-T4: "Bring to therapy" on each line of a review and "Bring every line to therapy". A flagged line is in "To bring up" and in the next brief.
- [x] M28-T5: The backup as a schedule, off until the owner turns it on, running `ATLAS_BACKUP_COMMAND` or, in development, `scripts/backup.sh`.

Done when a weekly review is produced on schedule from invented data, and every paragraph in it carries citations: `test_a_weekly_review_is_produced_on_schedule_and_every_paragraph_is_cited`.

### M27 Library (branch `m27-library` from `m26-experiments`, D-116; built unattended under D-114; merged 2026-12-22)

- [x] M27-T1: `library_items` and `highlights` (migration 0045), their routes and the page `/library`.
- [x] M27-T2: A test that highlight text never reaches the pipeline and the owner's note does: `test_highlight_text_never_reaches_the_pipeline_and_the_owners_note_does`.
- [x] M27-T3: The recommendations job (migration 0046) and the `TitleSearch` interface. No real search adapter: with live providers nothing is suggested until the owner chooses one.
- [x] M27-T4: Save and dismiss, and why each was suggested.

Done when a recommendation shows the atlas items behind it and no fixture run produces a title that fails the existence check.

### M26 Experiments (branch `m26-experiments` from `m25-journeys`, D-115; built unattended under D-114; merged 2026-12-22)

- [x] M26-T1: `experiments` (migration 0044), its routes and the pages `/experiments` and `/experiments/:id`. Experiments on the timeline.
- [x] M26-T2: "Try an experiment about this" on a pattern card: the pattern's steps become the items the experiment concerns.
- [x] M26-T3: At the end the page asks how it went; the answer is a `note` source and closes the experiment, beside a chart of the watched signal over its days. Ljós is told the name for two weeks and may ask once.

Done when an invented four-week experiment closes with a chart and a note: `test_a_four_week_experiment_closes_with_a_chart_and_a_note` and `web/e2e/experiments.spec.ts`.

### M25 Journeys (branch `m25-journeys` from `m24-practices`, D-112; built unattended under D-107; merged 2026-12-22)

- [x] M25-T1: `journeys` and `journey_entries` (migration 0043) and their routes. With them, because the guardrail test demanded it once the table existed: conversation routes closed while a journey is in session, and the check `journey_guidance` with its fixtures.
- [x] M25-T2: `/journeys` and the preparation page: the checklist with its standing item, and no ready without a sitter unless the owner says so.
- [x] M25-T3: The in-session screen, and a voice note that is kept and not processed until afterwards.
- [x] M25-T4: The days after: notes, the mark to bring one to therapy, Ljós's follow-up by the owner's choice. Journeys on the timeline.
- [x] M25-T5: Journey records left out of every curated export by default, with a test.

Done when an invented journey passes through every stage and the in-session test proves no model call is made. The first is a browser test (`e2e/journeys.spec.ts`); the second is `test_while_a_journey_is_in_session_no_conversation_route_answers_and_no_model_is_called`.

### M24 Practices (branch `m24-practices`, D-111; built unattended under D-107; merged 2026-12-22)

- [x] M24-T1: Vocabulary version 7 with the source kind `note` (D-059); `practices` and `practice_sessions` (migration 0040) and their routes.
- [x] M24-T2: Four built-in practices, links to the owner's own apps, and the page `/practices`.
- [x] M24-T3: A practice written from what the atlas has seen lately: a new draft prompt, checks in code, and a draft the owner must read before it can be used (migration 0041).
- [x] M24-T4: The session player: the words, a timer, a check-in before and after, a note. Sessions on the timeline.
- [x] M24-T5: A practice linked to a coping tool in the atlas, and Ljós given its name beside that tool's handle (migration 0042).

Done when a generated practice is run and its note reaches the atlas. It is a backend test (`test_a_generated_practice_is_run_and_its_note_reaches_the_atlas`) and a browser test (`e2e/practices.spec.ts`).

### M23 Timeline (branch `m23-timeline`, D-110; built unattended under D-107)

- [x] M23-T1: `GET /timeline` over sources, atlas events, therapy appointments and regimen changes. Nothing is stored for it.
- [x] M23-T2: The page `/atlas/timeline`: mood and the body series the owner picks above what happened, on one time axis. "Timeline" in the navigation.
- [x] M23-T3: `calendar_feeds` and `calendar_items` (migration 0039), the `CalendarFetcher` interface with its fake, and the worker job that reads a calendar. Read-only.
- [x] M23-T4: `TimeChart` takes markers; regimen changes are dashed vertical lines on the timeline's charts and on every chart of `/signals`.

Done when mood, one body series and regimen changes can be seen together over three months of invented data. It is a browser test: `e2e/timeline.spec.ts`.

### M22 Body signals (branch `m22-body-signals`, D-109; built unattended under D-107)

- [x] M22-T1: `signal_series`, `signal_points` and `signal_imports` (migration 0038) and their routes. One value for one moment in a series.
- [x] M22-T2: `SignalImporter`, with importers for the Apple Health export and for CSV, read by the worker from a file the browser sent to storage. The file is removed once read.
- [x] M22-T3: Manual entry for any series: the page `/signals`, a value by hand, the latest values, the owner's series.
- [x] M22-T4: One chart for each series the owner has switched on, a period, the switch, the form to bring a file in and what became of each file. "Body signals" in the navigation.

Done when an invented health export imports twice with no duplicate points. It is a test in both places: `test_an_invented_health_export_imports_twice_with_no_duplicate_points` and `e2e/signals.spec.ts`.

### M21 Medication and supplements (branch `m21-medication`, D-108; built unattended under D-107)

- [x] M21-T1: `substances`, `regimens`, `intake_events` and `lab_results` (migration 0037) and their routes. A dose is text and nothing reads it. No reminders (D-107).
- [x] M21-T2: The page `/medication`: the list for any day with Taken, Skipped and Late, what the owner takes, lab results; "Medication" in the navigation; one card on home while a dose of today has nothing logged.
- [x] M21-T3: A dose told to Ljós: code reads the owner's message against their own list (`POST /intake/told`), the page offers it, and the owner's tap writes it. No model is involved.
- [x] M21-T4: The history for a prescriber: `GET /medication/export` and the page `/medication/history`, printed from the browser. Counts, no percentage.
- [x] M21-T5: A dosing or interaction question from the owner must be handed to a prescriber or pharmacist; 22 and 16 fixtures in `evals/companion/guardrails.json`.

Done when a week of regimens can be logged on a phone-width screen and every dosing fixture is redirected. Both are tests: `e2e/medication.spec.ts` and `test_every_dosing_fixture_is_refused_and_redirected`.

### M20 Therapy hub (branch `m20-therapy-hub`, D-106; merged 2026-12-09)

- [x] M20-T1: `therapy_appointments` and `homework_items` (migration 0031), their routes, the `/therapy` page, "Therapy" in the navigation, and what is due on home. Nothing says "late".
- [x] M20-T2: The transcript gaps from D-025: the recording on the session's page with a timeline of who speaks and "Play from" on each line; quotes marked in the transcript; concept chips under a line; counts of what was drawn. `GET /sources/{id}/drawn`.
- [x] M20-T3: `insights` (migration 0032) and the summary of a session, written by a model after the commit from the session's committed statements; every paragraph cites what it rests on, and code drops one that does not. `GET /insights`, `GET /insights/{id}`, `GET` and `POST /sources/{id}/summary`.
- [x] M20-T4: The brief before a session, built by code with no model; the owner's own edited version kept on the appointment; printed from the browser, which also saves a PDF. Migration 0033. `GET`, `POST` and `PUT /therapy/brief`; the page `/therapy/brief/{appointment}`.
- [x] M20-T5: Homework proposed after a session: the owner's `intention` statements by code, the therapist's suggestions by one model call whose exact words code checks. Take it, change it, refuse it, finish it. Migration 0034.
- [x] M20-T6: "Bring to therapy" on a concept, a relationship, a quote, a pattern, tension or blind spot, a statement Ljós noted, and a paragraph of a summary; listed on `/therapy` with the owner's note; a fourth part of the brief. `therapy_flags` (migration 0035).
- [x] M20-T7 (added, D-106): "Points outward" (plan v2 section 8.7). Ljós is told of an appointment within a week; code refuses a reply that names a session to come otherwise. Migration 0036 lets his role read appointments. Fixtures in `evals/companion/guardrails.json`.

Done when the owner prepares one real session with a brief. That is the owner's to do (item 105).

### M19 Export and restore (branch `m19-export`, D-105; merged 2026-12-09)

- [x] M19-T1: Full export: one zip with a manifest, one JSON Lines file per table, the vocabulary file and every file a row names; written by the worker from one snapshot; `exports` (migration 0030); `POST /exports`, `GET /exports`, `GET /exports/{id}`; "Export" in Settings.
- [x] M19-T2: Restore into an empty space, all or nothing: `POST /imports`, `POST /imports/{id}/complete`; "Restore from an export" in Settings. The round-trip test covers every table and compares the rows.
- [x] M19-T3: Three curated profiles, with no quotes and no other people unless chosen; built from six atlas tables and nothing else; every export a row of the log; `GET /export-profiles`.
- [x] M19-T4: Delete everything: `POST /delete-everything` with the password again; every row and every file, the account kept; a browser test of export, delete everything and restore.
- [x] M19-T5: Deleted rows, `review_decisions` and `item_edits` flagged in the full export's manifest and checked on restore; none in any curated export, tested for every profile and choice.

Done when an export restores into an empty instance with matching row counts.

### M18 Atlas views (branch `m18-atlas-views`, D-104; merged 2026-12-09)

- [x] M18-T1: Territories and routes in `GET /map` and the renderer: a theme as a shaded, dashed area with its name and label; a pattern as a dotted line through its steps with arrowheads; both can be switched off.
- [x] M18-T2: `GET /patterns`, `/patterns/{id}`, `/tensions`, `/blind-spots`; the page `/atlas/patterns` with a card for each; markers for tensions and blind spots on the map; a marker or a route opens its card beside the map.
- [x] M18-T3: `GET /unsorted` and `/unsorted/{id}/evidence`; the page `/atlas/unsorted`, grouped by suggested type; a count on the map's link.
- [x] M18-T4: A crowded region packs down to 6 units (from 14); the map zooms deeper when it is crowded, and landmarks packed closer than their size are drawn as dots until the zoom gives them room.
- [x] M18-T5: Up to three patterns, tensions or blind spots that rest on what a message found reach Ljós with their labels (`grounding_v4`); a reply that cites one must be worded as a guess; its chip says what it is.

Done when one pattern card is backed by events from two or more sources and opens to its quotes.

### M17 Analysis jobs (branch `m17-analysis`, D-103; merged 2026-12-09)

- [x] M17-T1: The runner (`backend/atlas/analysis/`): four item jobs queued after every commit and every change by the owner, one waiting job of a kind; reads `GraphStore` with evidence; each run replaces the run before. Derived rows are hidden from every ordinary read.
- [x] M17-T2: Themes: clustering inside each life area, ids kept by overlap, names from the small model checked by code, `themes` and `theme_members` (migration 0029).
- [x] M17-T3: Patterns: a sequence of two or more steps in two or more events from two or more sources, with `HAS_STEP` and `SEEN_IN`.
- [x] M17-T4: Tensions from `CONFLICTS_WITH`, from evidence both ways on a concept, and from a link said both ways, with `BETWEEN`.
- [x] M17-T5: Blind spots: observed or hypothesis concepts in two or more sources, with `CONCERNS`.
- [x] M17-T6: Two invented graphs with what is expected (`evals/analysis/`), `make eval-analysis-fake` and `make eval-analysis`.
- [x] M17-T7: Decided by the owner on 2026-12-09: D-013 rule 6 is not relaxed. Nothing changed.

Done when the analysis scorecard meets its targets and re-running any job leaves identical row counts.

### M16 All inputs and bulk import (branch `m16-inputs`, D-102)

- [x] M16-T1: Importers for a folder of text or Markdown entries, a folder of recordings and a claude.ai export (`backend/atlas/importers/`), one runner, `make import`. Idempotent; bulk by default.
- [x] M16-T2: `ExtractionBatches` interface, Claude adapter and fake; a source marked `bulk` runs statements and concepts through batches and waits for them; batch calls marked and counted at half (migration 0028). No live or batch call made.
- [x] M16-T3: Vocabulary version 6 with `test_data`; existing test-data sources moved to the kind and the flag removed (migration 0027).
- [x] M16-T4: A recording can say it has up to three voices; the transcriber is told; the voice check asks which voice is the therapist when there are more than two.

Done when the owner's backlog is in. The backlog is the owner's to import; Claude Code works on invented fixtures only.

### M15 Curiosity (branch `m15-curiosity`, D-100; merged 2026-12-09)

- [x] M15-T1: Coverage measures over the graph, by life area, concept type and group (`graph/coverage.py`).
- [x] M15-T2: `question_candidates` (migration 0024), tiers, and the planner in the worker after every commit and every change by the owner; the Curiosity block and the `asked` field (`grounding_v3`).
- [x] M15-T3: `topic_preferences` (migration 0025), `GET` and `PUT /topics`, the topics part of Settings, the Off-limits block, and "not now" by a button or in the owner's words from inside a conversation; the journal's prompt draws on the queue.
- [x] M15-T4: The limits of 8.5 in code, a test or more to each: a question from the queue is a new subject, the queue is not offered where none may be raised, and none may rest on an off-limits item.
- [x] M15-T5: Scorecard fixtures: fifty "not now" conversations, the intake-form test (a run of fact questions fails its row), and the thinnest-region cases. One live run.

Done when Ljós asks about the thinnest region in a fixture atlas, never asks about a "not now" topic across 50 fixture conversations, and the intake-form test passes.

### M14 Journal (branch `m14-journal`, D-099)

- [x] M14-T1: `/journal` with freeform entries that save as they are written, and the list; `journal_entries` (migration 0021); Done makes a `journal` source.
- [x] M14-T2: A guided entry from the one prompt Ljós offers, built by code; the prompt is stored beside the entry and outside the segments (migration 0022).
- [x] M14-T3: Recording in the browser, kept through the voice note path, with a spoken entry in the journal.
- [x] M14-T4: `ImageReader` interface, Claude adapter and fake; a photographed page is read by the worker and checked by the owner before it is sent (migration 0023). No live call made.
- [x] M14-T5: A file can be dropped on the Sources upload card (closing D-025's gap) and on `/journal`: a picture, a recording or a text file.

Done when each of the four ways in produces a source that reaches the map.

### M13 Check-in (branch `m13-check-in`, D-098)

- [x] M13-T1: Vocabulary version 5 with `check_in`; `check_ins` (migration 0020) and `POST`/`GET /check-ins`; a note becomes a `check_in` source and goes through the pipeline and the review window.
- [x] M13-T2: The check-in control: `/check-in`, the home card for today, and a "Check in" button in a conversation. Browser test at 390 px.
- [x] M13-T3: Charts drawn with `d3-scale` and `d3-shape` through one `TimeChart` component (D-098); mood and energy over 14, 30 or 90 days on `/check-in`, with a table of every value.
- [x] M13-T4: The last three check-ins in Ljós's "Now" block as numbers only, citable; a low check-in (mood 1 or 2, under 12 hours old) turns him quiet and offers the plan once.

Done when a check-in takes under 30 seconds on a phone-width screen and its note reaches the atlas.

### M12 Character, first meeting and return

- [x] M12-T1: Placeholder persona `persona_v1.md`, drafted from `docs/LJOS.md` at the owner's request; the owner's line-by-line review is deferred (D-096).
- [x] M12-T2: The first meeting: Ljós speaks first with a scripted opening, asks at most five questions (held by code), says in a fixed line that what he heard is going on the map, and the way leads through the review window to the map (D-097).
- [x] M12-T3: Playback (one a reply, three a conversation), the owner's answer as a verdict on the statement (`statement_reviews`, migration 0018), a proposed state that code decides, and the limits of 8.5 held by code (D-097).
- [x] M12-T4: `/atlas/noted`: what a conversation put in the atlas and what he noticed that is not there yet; confirm, correct (an edit job) and remove (a soft-delete job); a waiting note can be dismissed (D-097).
- [x] M12-T5: The return greeting, built by code from the four sources in order, a choice after a long gap, never a word about time away; a greeting that asks opens the conversation as his first turn. Migration 0019 (D-097).
- [x] M12-T6: Guardrail classifiers from 8.7 with fixtures for each rule (`evals/companion/guardrails.json`): diagnosis, dosing, guilt and evidence only are held by code; "not now", journeys and pointing outward wait for their milestones. The scorecard measures guilt (D-097).
- [x] M12-T7: Region light: `GET /map` gives each region a `light` from the quotes behind what is drawn there (a guess lights nothing; no date or visit is read), and the renderer draws it (D-097).

### M11 Memory and grounded replies: done, merged 2026-12-07

- [x] M11-T1: Retrieval: the message embedded, nearest statements and concepts, one step through the graph, quotes.
- [x] M11-T2: `profile_briefs`, rebuilt after a commit and after an owner's change. Migration 0017.
- [x] M11-T3: Summaries and open threads, written by the worker when a conversation has ended.
- [x] M11-T4: The context builder with handles, a budget and cached blocks.
- [x] M11-T5: The structured reply and its checks; one more asking, then a fixed line (D-095).
- [x] M11-T6: `companion_notes`, linked to statements after commit.
- [x] M11-T7: Cited-item chips that open the map on the concept's evidence.
- [x] M11-T8: The companion scorecard with 18 invented cases; `make eval-companion` and `make eval-companion-fake`.

### M10 Conversation into the atlas: done, merged 2026-12-07

- [x] M10-T1: `segment_from` and `segment_to` on `runs` (migration 0016); owner turns become segments on the `chat` source.
- [x] M10-T2: Batches on a two-minute pause and at the end; reprocessing retracts all batches. The natural-break trigger waits for M11-T5 (D-094).
- [x] M10-T3: `statements_chat_v1`.
- [x] M10-T4: Batches in the review window, with a link from the conversation. Ljós announcing it himself waits for M12 (D-094).
- [x] M10-T5: The `chat_one` fixture and two conversation measures in the scorecard.
- [x] M10-T6: No statement quotes a turn of Ljós.

### M9 The safety floor: done, merged 2026-12-07 (wording NOT reviewed by the owner)

- [x] M9-T1: `safety_plan`, `GET/PUT /safety-plan`, the `/plan` page with an editor. Migration 0015.
- [x] M9-T2: The safety check: prompt, phrase list, four classes, fail-safe (D-093).
- [x] M9-T3: Scripted replies for `distress` and `crisis`; `safety_events`.
- [x] M9-T4: 46 invented turns; `make eval-safety` and `make eval-safety-fake`.
- [x] M9-T5: `low` moves Ljós to quiet; the plan is offered once.
- [ ] Owner: read the six draft files (D-093) and write the bad-day plan. Until then Ljós is not for real use.

### M8 Conversation backbone: done, merged 2026-12-07

- [x] M8-T1: Vocabulary version 4: `chat` and `open`. Migration 0013.
- [x] M8-T2: `ConversationModel`, the Claude adapter with streaming, the scripted fake.
- [x] M8-T3: The three tables and the routes. Migration 0014.
- [x] M8-T4: The companion module with a minimal context (standing prompt is a stand-in, D-092).
- [x] M8-T5: The conversation screen.
- [x] M8-T6: The write guard, proven by tests.

### M7 The space shell and home: done, merged 2026-12-07

- [x] M7-T1: The map at `/atlas`; navigation with the three layers.
- [x] M7-T2: The `Ljos` component with four states and reduced motion.
- [x] M7-T3: `GET /home` and the home page.
- [x] M7-T4: Phone-width layouts.
- [x] M7-T5: Browser tests for the new routes.

### M6R Review, edits and soft deletion (plan v2 sections 6A and 11): done, merged 2026-12-05

- [x] M6R-T1: Vocabulary: `needs_review` in `source_status`. Approved (D-059).
- [x] M6R-T2: Migration: `deleted_at`, `deleted_reason`; `review_decisions`, `item_edits`; `review_mode` per source kind.
- [x] M6R-T3: The shared live-rows filter, every existing read moved onto it, and a test that fails if a query skips it.
- [x] M6R-T4: Pipeline split: matching before the pause, `Wait` at `needs_review`, `commit` applies decisions. With review off, behaviour unchanged.
- [x] M6R-T5: Fingerprints and pre-filled decisions after a reprocess.
- [x] M6R-T6: Review routes and the review window.
- [x] M6R-T7: Edit, soft-delete, restore, merge and split as worker jobs; panel controls and item history.
- [x] M6R-T8: `/atlas/deleted` with restore, and purge in settings.
- [x] M6R-T9: `/review/quality` counts; reprocess and retraction tests over deleted and edited rows.
- [x] M6R-T10: Browser test for review, edit, reject, delete and restore.

## Milestone reports

### M26 to M29 (2026-12-10 and 11), branches `m26-experiments`, `m27-library`, `m28-reviews` and `m29-depth`, built unattended under D-114; four pull requests, merged 2026-12-22

- What it is: Experiments (a title, a question, a signal to watch, dates; closed with a chart and a note). The library (items, highlights in the author's words, and suggestions checked before they are shown). Schedules read by the worker, weekly and monthly reviews with every line cited, a card on home, lines of a review as notes for therapy, the backup as a schedule. Coach and challenger stances, framework terms as a lens on the map, the network view, and the Neo4j evidence.
- Migrations 0044 to 0049. No vocabulary change, no notification, no service added, no change to the persona file or to any safety script or threshold.
- Decisions: D-114 (the night's terms), D-115 to D-118 (one per milestone), D-119 (the review: eleven faults fixed, five left and listed).
- Verified: `make verify` before every commit (last: see the session log). `make e2e` on the scratch stack on the last branch, every spec. The four replayed scorecards. The pull requests' own checks: see the session log.
- Not verified: anything against a live model (the stance files, the recommendation prompt, the experiment block); any page by eye; the backup schedule with the real script; the scheduler over real days (the tests move the due time by hand); the network view on a large atlas.
- Not done: M29-T4, which is the owner's decision. The live companion scorecard for the challenger. A title look-up service. A page to edit framework terms.
- Live runs: none.
- For the owner: items 168 to 185 under "Needs the owner".

### Review of M21 to M25 (2026-12-10), branches `review-m21-m23`, `m24-practices` and `m25-journeys`; three pull requests, merged 2026-12-22

- What it is: the owner asked for a review of the unattended night for security issues and bugs, then for every finding to be fixed and two of Ljós's checks to be narrowed. 22 findings, R-01 to R-22, in D-113.
- The most serious, all fixed: a calendar's name was looked up twice, so a name that answered differently the second time reached an address inside the network (R-01); two of Ljós's checks refused ordinary replies about a walk, a boss or a holiday (R-02, R-03); a voice note still recording when the session ended was lost (R-04); a dose logged in the morning disappeared when the dose was changed that day (R-05); an Apple Health day total was near double (R-06).
- Where: R-01, R-02, R-05 to R-10, R-12, R-13 (calendar), R-15, R-18, R-19 and R-21 on `review-m21-m23` (pull request #6, seven commits). R-11, R-13 (links) and R-22 on `m24-practices` (#4). R-03, R-04, R-14, R-16, R-17 and R-20 on `m25-journeys` (#5).
- Narrowed, on the owner's word: the check for a question about a dose (fixtures now 40 blocked, 42 allowed) and the check for guidance on a journey (17 blocked, 18 allowed). Every line that was blocked before is still blocked. What each gives up is in D-113.
- No migration, no vocabulary change, no notification, no change to the persona file.
- Verified: every fix has a test that fails without it, save R-20 (itself a test) and R-22 (a line removed). `make verify` before every commit (last, on `m25-journeys`: 1400 backend, 304 web). `make e2e` on the scratch stack on `review-m21-m23` (32 passed) and on `m25-journeys` (34 passed, on the second run; the first had one failure by time, see Known issues). The four replayed scorecards on both, every target met. A trial merge of the three branches in order: no conflict, and the full backend and web tests pass on the result (1472 backend, 305 web).
- Not verified: either narrowed check against a live model; the calendar fetcher against a real address; the health importer against a real export; a voice note in a real browser (the fix is held by component tests with a stand-in recorder); any page by eye.
- Live runs: none.
- For the owner: items 161 to 167 under "Needs the owner", and D-113.

### M25 Journeys (2026-12-10), branch `m25-journeys`, built unattended under D-107; merged 2026-12-22

- Built, one commit per task, T1 to T5 of plan v2 section 11. Choices in D-112. No vocabulary change, no notification, no change to the persona file, to a safety script or to a threshold. One check on Ljós's replies was tightened and fifteen guardrail fixtures added, as D-107 allowed; none was loosened. One new block in Ljós's context (a draft), given only by the owner's choice.
- T1: the tables, the routes, the closed door and the new check. T2: preparing. T3: the session screen and the held voice note. T4: the days after, Ljós's follow-up, the therapy mark, the timeline. T5: curated exports.
- Migration 0043. New tables: `journeys`, `journey_entries`, each with `user_id` and a row-level policy, each in the full export. The companion's role reads five columns of `journeys` and none of the owner's words.
- Done when ("an invented journey passes through every stage and the in-session test proves no model call is made"): met. In a browser on the scratch stack at 390 px: a journey is named, prepared, refused ready with no sitter, made ready with one, begun; the session screen has no navigation, no Ljós, no text box and nothing moving; `GET /conversations` answers 409 `journey_in_session`; the session is ended with two taps; a note is written, marked for therapy and read into the atlas; the journey is closed. The backend test sends five conversation requests in session and finds no call to any model, no safety event, no turn stored, and the door open again afterwards.
- Verified: `make verify` in one run before every commit (last: 1374 backend, 301 web). `make e2e` on the scratch stack (34 passed, one new). `make eval-fake`, `make eval-companion-fake`, `make eval-safety-fake` and `make eval-analysis-fake`: every target met, with the tightened check in force. Test and scratch databases only.
- Not verified: the session screen by eye, on a phone, in the dark; a voice note recorded in a real browser; the new check and the follow-up block against a live model; migration 0043 on the development database.
- Live runs: none. No batch call.
- Not built, with reasons in D-112: reminders; closing more than conversation in session; marked notes in the brief; a screen to include journeys in a curated export.
- Departures from the plan: columns beside the plan's; a third entry phase, `session`; three routes beside the plan's four; Ljós's follow-up is by the owner's choice on each journey, not automatic; the therapy flag is a mark on the entry, not a row in `therapy_flags`; the guardrail of T3 was built in T1's commit.
- For the owner: items 150 to 160 under "Needs the owner".

### M24 Practices (2026-12-10), branch `m24-practices`, built unattended under D-107; merged 2026-12-22

- Built, one commit per task, T1 to T5 of plan v2 section 11. Choices in D-111. One vocabulary change, the one approved in D-059 (`note`). One new prompt (a draft for practice scripts) and one new block in Ljós's context (a draft); the persona file is unchanged. No notification. No safety script or threshold changed, no check loosened.
- T1: vocabulary 7 and the tables. T2: the built-in set, links, the page. T3: a practice written from the atlas, checked in code, a draft until read. T4: the player, and sessions on the timeline. T5: the link to a coping tool, and Ljós.
- Migrations 0040 to 0042. New tables: `practices`, `practice_sessions`, each with `user_id` and a row-level policy, each in the full export. The companion's role reads `practices` and nothing of the sessions.
- Done when ("a generated practice is run and its note reaches the atlas"): met with the fake model. In a browser on the scratch stack: a journal entry today, "Write one from my atlas", the draft read and kept, the practice begun and ended, a note written, the note's source processed, the session on the timeline. The backend test follows the note through the pipeline to a statement.
- Verified: `make verify` in one run before every commit (last: 1343 backend, 288 web). `make e2e` on the scratch stack (33 passed, one new). `make eval-fake`, `make eval-companion-fake`, `make eval-safety-fake` and `make eval-analysis-fake`: every target met. Test and scratch databases only.
- Not verified: any generated script from a real model; the practice prompt and Ljós's new block against a live model; linking in a browser (backend and component tests only); how the pages look, by eye; migrations 0040 to 0042 on the development database.
- Live runs: none. No batch call.
- Not built, with reasons in D-111: audio; reminders; anything that says a practice helped; a stricter check on Ljós naming practices; practices in a curated export.
- Departures from the plan: columns beside the plan's on `practices`; `audio_key` exists and is never written.
- For the owner: items 141 to 149 under "Needs the owner".

### M23 Timeline (2026-12-10), branch `m23-timeline`, built unattended and merged under D-107

- Built, one commit per task, T1 to T4 of plan v2 section 11. Choices in D-110. No vocabulary change, no prompt change, no notification, no model anywhere in it.
- T1: the timeline route. T2: the timeline page. T3: the owner's calendar, read-only, through a new provider interface. T4: markers on charts.
- Migration 0039. New tables: `calendar_feeds`, `calendar_items`, each with `user_id` and a row-level policy, each in the full export. One new provider interface (`CalendarFetcher`) with a fake. One dependency made direct (`python-dateutil`, already installed).
- Done when ("mood, one body series and regimen changes can be seen together over three months of invented data"): met. In a browser on the scratch stack: thirty check-ins and thirty nights of sleep over 88 days, something taken since day 80 whose dose changed on day 40; the page shows both charts over the same 90 days, each with the start and the change as dashed lines and in words, and both are on the line beneath. A second test adds a calendar at 390 px and sees its items on the line.
- Verified: `make verify` in one run before every commit (last: 1292 backend, 277 web). `make e2e` on the scratch stack (32 passed, two new). `make eval-fake`, `make eval-companion-fake`, `make eval-safety-fake` and `make eval-analysis-fake`: every target met. Test and scratch databases only.
- Not verified: the real calendar fetcher against any real address (item 134); it was run only against a stand-in transport and, for private addresses, against the resolver of this machine. A real calendar file: the reader has met invented files only. How the page looks: no screen was looked at by eye. Migration 0039 on the development database.
- Live runs: none. No batch call. No outbound fetch.
- Not built, with reasons in D-110: experiments, journeys and practice sessions on the line; a schedule for reading calendars; anything computed across two series.
- Departures from the plan: columns beside the plan's on both calendar tables; no schedule for the "ICS import job" (it runs when asked).
- For the owner: items 133 to 140 under "Needs the owner".

### M22 Body signals (2026-12-10), branch `m22-body-signals`, built unattended and merged under D-107

- Built, one commit per task, T1 to T4 of plan v2 section 11. Choices in D-109. No vocabulary change, no prompt change, no notification, no model anywhere in it.
- T1: three tables and their routes. T2: the importer interface, two importers and the worker job that reads an uploaded file. T3: the page and manual entry. T4: the charts, the switches and the import form.
- Migration 0038. New tables: `signal_series`, `signal_points`, `signal_imports`, each with `user_id` and a row-level policy, each in the full export. The upload's key is registered, so a file still waiting goes with "Delete everything".
- Done when ("an invented health export imports twice with no duplicate points"): met on invented data. Through the API and the worker: the second import reads the same number of values and adds none, and the count of points does not move. In a browser at 390 px on the scratch stack, with real object storage and the worker: a value by hand, the export brought in, a series switched on and charted, the same file again reported as "Nothing new".
- Verified: `make verify` in one run before every commit (last: 1252 backend, 271 web). `make e2e` on the scratch stack (30 passed, one new). `make eval-fake`, `make eval-companion-fake`, `make eval-safety-fake` and `make eval-analysis-fake`: every target met. Test and scratch databases only.
- Not verified: a real health export, of any size (item 126); the importer has met one invented file, plain and zipped, and six broken ones. An upload of hundreds of megabytes through a signed link. How the page and the charts look: no screen was looked at by eye. Migration 0038 on the development database.
- Live runs: none. No batch call.
- Not built, with reasons in D-109: Ljós knowing of a signal; a signal on home; signals in a curated export; editing a value; a connection to any service.
- Departures from the plan: none in the tables. Routes beside the plan's: `/signal-imports` (create, complete, list) and removal of a series and of a point.
- For the owner: items 125 to 132 under "Needs the owner".

### M21 Medication and supplements (2026-12-10), branch `m21-medication`, built unattended and merged under D-107

- Built, one commit per task, T1 to T5 of plan v2 section 11. Choices in D-108. No vocabulary change, no prompt change, no notification.
- T1: four tables and their routes. T2: the medication page and a card on home. T3: a dose told to Ljós, offered by code and written by the owner's tap. T4: the history for a prescriber. T5: a new check on Ljós's replies for dosing and interaction questions, with fixtures.
- Migration 0037. New tables: `substances`, `regimens`, `intake_events`, `lab_results`, each with `user_id` and a row-level policy, each in the full export without anyone adding it; a lab result's file is registered so it travels with the archive and goes with "Delete everything".
- Done when ("a week of regimens can be logged on a phone-width screen and every dosing fixture is redirected"): met on invented data. In a browser at 390 px on the scratch stack, a regimen taken twice a day is added, seven days are filled in, the page never scrolls sideways, a change of dose keeps the earlier regimen, and the history lists both. Each of the 22 dosing questions, sent through a conversation whose scripted model answers twice with advice or twice without pointing anywhere, ends in the fixed line that names a prescriber or pharmacist.
- Verified: `make verify` in one run before every commit (last: 1229 backend, 260 web). `make e2e` on the scratch stack (29 passed, two new). `make eval-fake`, `make eval-companion-fake`, `make eval-safety-fake` and `make eval-analysis-fake`: every target met. Test and scratch databases only.
- Not verified: anything with a real model (see item 123). The printed history: the page reuses the brief's print stylesheet and was not looked at on paper or in a print preview. An attached lab file with real object storage: the tests use the in-memory store. How the new screens look: no screen was looked at by eye. Migration 0037 on the development database.
- Live runs: none. No batch call.
- Not built, with reasons in D-108: reminders; medication in a curated export; medication given to Ljós; editing a lab result; any chart.
- Departures from the plan: no `reminders` table; routes beside the plan's seven (changes and deletion of a substance, deletion of a regimen and of an intake event, the three lab routes, `POST /intake/told`); "adherence" given as counts.
- For the owner: items 116 to 124 under "Needs the owner".

### M20 Therapy hub (2026-12-09), branch `m20-therapy-hub`, merged into `main` on the owner's word

- Built, one commit per task, T1 to T6 of plan v2 section 11, and a seventh the M12 guardrail test called for ("points outward", section 8.7). Two more commits fix earlier tasks: T2's concept chips became a group of links, and the navigation wraps on a phone now that its first group has five tools. Choices in D-106. No vocabulary change.
- T1: appointments and homework, the `/therapy` page, what is due on home. T2: the recording with a speaker timeline, marked quotes, concept chips and counts on a session's page. T3: `insights` and a summary of each session. T4: the brief, built by code, edited by the owner, printed from the browser. T5: homework proposed from the owner's intentions and the therapist's suggestions. T6: "Bring to therapy". T7: Ljós and an appointment within a week.
- Migrations 0031 to 0036. New tables: `therapy_appointments`, `homework_items`, `insights`, `therapy_flags`, each with `user_id` and a row-level policy, each in the full export without anyone adding it.
- Done when ("the owner prepares one real session with a brief"): the owner's to do. On invented data, in a browser on the scratch stack (`e2e/therapy.spec.ts`): an invented recording is added, its summary appears with what each paragraph rests on, a paragraph is flagged, homework and an appointment are added, the brief opens with the flag and the homework in it, the owner's edited version replaces it, and none of the three pages scrolls sideways at 390 px.
- Verified: `make verify` for every commit, in one run or in its parts (the session log says which; last full run: 1140 backend, 246 web). `make e2e` on the scratch stack (27 passed, one new). `make eval-fake`, `make eval-companion-fake` and `make eval-analysis-fake` after T7: every target met, and the new check on Ljós's replies refused none of the 74 replayed ones. Test and scratch databases only.
- Not verified: anything with a real model. The summary and the homework suggestions have only met the fakes: whether a real model keeps to the two draft prompts, and how often code drops what it writes, is unknown. The player with a real recording (the invented one is seconds long). The printed page and the PDF: the print stylesheet was written and not looked at on paper or in a print preview. How the new screens look: no screen was looked at by eye. Migrations 0031 to 0036 on the development database.
- Live runs: none. No batch call.
- Not built, with reasons in D-106: the note on how a piece of homework went; Ljós asking about homework near its date; a brief that rebuilds itself; a PDF made by the app; a live scorecard for summaries or suggestions; a case for "pointing outward" on the companion scorecard; a summary given to Ljós.
- Departures from the plan: a seventh task; routes beside the plan's five (`/sources/{id}/drawn`, `/sources/{id}/summary`, `/insights/{id}`, `PUT /therapy/brief`, the four flag routes, changes and deletion of one appointment or homework item); `brief_insight_id` added in T4's migration, not T1's; more columns than the plan's on all three of its tables; `outcome_source_id` exists and is never set.
- For the owner: items 104 to 115 under "Needs the owner".

### M19 Export and restore (2026-12-09), branch `m19-export`, merged into `main` on the owner's word

- Built, one commit per task, T1 to T5: the full export and its log (T1, migration 0030); restore into an empty space (T2); curated profiles (T3); delete everything (T4); flags for what the owner deleted, rejected and changed, and their absence from curated exports (T5). Choices in D-105. No vocabulary change.
- Done when ("an export restores into an empty instance with matching row counts"): met on invented data, three ways.
  - `test_an_export_restores_into_an_empty_space_with_matching_rows`: a space with a row in every exported table (a test fails if a table has none) is exported, emptied and restored for another user. Every table has the same number of rows, and a second export from the restored space is the first one line for line, but for the user and the file keys. The three files are there under the new keys.
  - `test_an_export_is_uploaded_and_restored_by_the_worker`: the same through `POST /imports` and the worker.
  - In a browser on the scratch stack (`e2e/zz_export_restore.spec.ts`): Export everything, Download, a restore refused while the space holds something, a wrong password refused, Delete everything, Restore from the downloaded file; sources, landmarks and check-ins are what they were.
  - Not met on the owner's data, which Claude Code does not read, nor on two separate databases: the "empty instance" of the tests is an emptied space in the same database, and in the browser test the same user after "Delete everything".
- Verified: `make verify` before every commit (last: 1021 backend, 212 web); `make e2e` on the scratch stack (26 passed, one new); `make eval-fake`, `make eval-companion-fake` and `make eval-analysis-fake` after T5 (no row missed). Test and scratch databases only.
- Not verified: anything at real size (an archive with hours of recordings; the upload of a large archive through a five-minute link; the worker's disk). Migration 0030 on the development database. A restore into a second database. How the four new parts of Settings look: no screen was looked at by eye, at any width; no screen reader. An archive written by one version and restored by another is refused by design and so was not tried.
- Live runs: none. Nothing in M19 calls a provider.
- Not built, with reasons in D-105: a command line; encryption; expiry of an archive; restore across versions; export or deletion of one tool's data; the journeys and medication choices (no tables yet).
- Departures from the plan: `POST /imports` is two steps; routes beside the plan's three (`GET /exports`, `GET /export-profiles`, `POST /imports/{id}/complete`, `POST /delete-everything`); `exports` has six more columns; no import command (v1), only the routes (v2).
- For the owner: items 94 to 103 under "Needs the owner".

### M18 Atlas views (2026-12-09), branch `m18-atlas-views`, merged into `main` on the owner's word

- Built, one commit per task, T1 to T5: territories and routes (T1); pattern cards, tension and blind spot markers and cards (T2); the unsorted tray (T3); closer packing and deeper zoom for a crowded map (T4); derived items in Ljós's retrieval with their labels (T5). Choices in D-104. No migration and no vocabulary change.
- Done when ("one pattern card is backed by events from two or more sources and opens to its quotes"): met on invented data. In a browser on the scratch stack (`e2e/atlas_views.spec.ts`): the card "dread, then going quiet, then relief" says "Seen in 2 events, from 2 sources", carries its hypothesis label, and opens to quotes from two sittings. The same through the API: `test_a_pattern_card_is_backed_by_two_sources_and_opens_to_its_quotes`. Not met on the owner's atlas, which Claude Code does not read: it needs the backlog in and the analysis jobs run.
- Verified: `make verify` before every commit (last: 960 backend, 199 web); `make e2e` on the scratch stack (25 passed, two new); `make eval-companion-fake`, `make eval-analysis-fake` and `make eval-fake` after T5 (every target met).
- Not verified: anything live; no live or batch provider call was made, so `grounding_v4` has only met the scripted fake. How any of it looks: no screen was looked at by eye, only asserted on in tests (colours, the shape of a territory, where a marker sits beside a large landmark, the arrowheads). A territory's outline is a convex shape around its members and is not cut at the region's border. The map with hundreds of real landmarks in a browser: crowding is covered by a layout test (420 in one region) and a component test (500 landmarks), not by a browser. Phone width for the two new pages and the card panel. A screen reader.
- Not built, with reasons in D-104: the network view and the timeline (v2 section 9.5 lists them; M18's tasks do not; the timeline is M23); themes in Ljós's retrieval; changing or deleting an item from the tray; labels that avoid each other on a crowded map; "start an experiment from a pattern card" (M26).
- Departures from the plan: none known. The plan's route table has `/atlas/patterns` only; tensions and blind spots are on that page too.
- For the owner: items 87 to 93 under "Needs the owner".

### M17 Analysis jobs (2026-12-09), branch `m17-analysis`, merged into `main` on the owner's word

- Built, one commit per task, T1 to T6: the runner and the hiding of derived rows (T1); themes with migration 0029 (T2); patterns (T3); tensions (T4); blind spots (T5); two fixture graphs and the scorecard (T6). Choices in D-103.
- Done when ("the analysis scorecard meets its targets and re-running any job leaves identical row counts"): met on the replayed scorecard, `make eval-analysis-fake`: recall and precision 100% for patterns, tensions, blind spots and themes; theme stability 100%; derived items with no evidence 0; rows changed by a re-run 0. The jobs are code, so a live run would differ only in theme names. The targets were chosen by Claude Code and both graphs are small and invented.
- Verified: `make verify` before every commit (last: 948 backend, 180 web); `make eval-analysis-fake`; `make eval-fake` and `make eval-companion-fake` with the jobs switched off (every target met, no row failed); `make e2e` on the scratch stack with the jobs running after each commit (23 passed).
- Not verified: anything live. No live or batch provider call was made, so the naming prompt has never met a model. The jobs on an atlas of real size (the patterns job compares every pair of events; themes merge groups one pair at a time). The resolution on anything but the two fixtures. Migration 0029 on the development database.
- Not built: any change for T7 (the owner decided to leave rule 6). Any API route or screen for derived items, and derived items in Ljós's retrieval (M18). The companion's database role has no grant on the two new tables.
- Departures from the plan: none known. Added beyond it: the switch `ATLAS_ANALYSIS_JOBS`, and three fields in test data.
- For the owner: items 79 to 86 under "Needs the owner".

### M16 All inputs and bulk import (2026-12-09), branch `m16-inputs`, merged into `main` on the owner's word

- Built, one commit per task, in the order T3, T2, T1, T4 (T1 and T4 waited for the owner's answers): the source kind `test_data` in place of the metadata flag, vocabulary version 6, migration 0027 (T3); the `ExtractionBatches` interface with a Claude adapter and a fake, bulk runs of the statements and concepts stages through batches, batch calls marked and counted at half price, migration 0028 (T2); three importers and `make import` (T1); up to three voices in a recording (T4). Choices in D-102.
- Done when ("the owner's backlog is in"): NOT met, and not Claude Code's to meet. What is shown instead, with invented archives and fake providers: each format is read, becomes sources, and reaches the atlas (`tests/test_importers.py`); importing twice makes nothing new; a bulk source reaches the same atlas as a direct one (`tests/test_bulk.py`).
- Verified: `make verify` before every commit (last: 906 backend, 180 web); `make eval-fake` after the statements stage was restructured (every target met); `make e2e` on the scratch stack after T4 (23 passed).
- Not verified: anything live. No live or batch provider call was made: the batch adapter has only met a stub of the SDK, and three voices have only met the fake transcriber and the fake model. The Claude export layout against a real export. Migration 0027's updates on rows of the old shape. `make import` itself was not run (it works on the development database by default); its command is exercised by tests through `main`. The bulk line on the source page and the three-voice check have component tests or none, no browser test.
- Not built, with reasons in D-102: an importer in the web; a control in the web to choose bulk, and bulk on "Extract again"; batches for speaker roles and match decisions; cancelling a batch at the provider; naming who the third voice is; a fourth voice.
- Departures from the plan: importers run from the command line; recordings are not imported as `archive`; T4 was built although no recording has a third voice today, on the owner's word that it must be possible.
- For the owner: items 73 to 78 under "Needs the owner".

### Code review of M0 to M15 (2026-12-09), branch `m15-curiosity`, done unattended, merged into `main` on the owner's word

- What it is: `docs/REVIEW_2026-12.md`. Five reviewers read the code by area; findings F-01 to F-65, most serious first, each with file and line, how it goes wrong, whether it was run or only read, and its status; what was not reviewed; and, for each of the twenty rules and each rule under `.claude/rules/`, what in the code holds it and what rests on a prompt or a convention.
- The five most serious, all fixed: a second message sent while Ljós was answering was answered under the first message's safety verdict (F-01); a failed write of the cost record stopped a crisis script from being said (F-02); `make e2e` ran destructive browser tests against the development stack (F-03); a conversation whose source the owner deleted came back as a new source (F-04); a second commit after "Extract again" ignored the second review (F-05).
- Fixed, 25: F-01 to F-07, F-09 to F-16, F-20, F-21, F-25, F-28, F-29, F-31, F-32, F-45, F-52, F-65. Fixed in part, 9: F-08, F-23, F-27, F-30, F-33, F-35, F-57, F-58, F-62. Left for the owner's word, 15, and not reached, 16: listed in the document.
- New since M15: migration 0026 (`conversations.retracted_at`); `POST /search` in place of `GET`; the refusals `relationship_exists` (now reached), `link_exists` and `source_changed`; `httpx2` declared directly (the SDK already required it); local ports published on this machine only; `make e2e` is the scratch run.
- Verified: `make verify` before every commit (last: 869 backend, 177 web); `make e2e` on the scratch stack after the last fix (23 passed); the three replayed scorecards after F-27. Six findings first only read were confirmed by the test written for their fix (F-06, F-11, F-15, F-16, F-25, F-28).
- Not verified: most findings marked Read that were not fixed are still only read. F-03 and F-07 cannot be tried against the development stack by the limits of the session. F-31 (the save as the tab closes) has a component test only; no real browser was closed on it. F-58's cause was not reproduced. No fix was tried with a live model: the changes to the reply path (F-01, F-02, F-12, F-13, F-33) were checked with the scripted model only.
- For the owner: items 62 to 70 under "Needs the owner", and D-101.

### M15 Curiosity (2026-12-09), branch `m15-curiosity`, built unattended, merged into `main` on the owner's word

- Built, one commit per task: coverage by life area, concept type and two groups of types, from the live graph (T1); `question_candidates`, three tiers, a planner that runs in the worker after every commit and every change by the owner, the Curiosity block with handles that can be asked about and never cited, and the `asked` field of a reply (T2); `topic_preferences`, `GET`/`PUT /topics`, "What Ljós asks about" in Settings, the Off-limits block in every reply, "Not now" as a button under a question from the queue and in the owner's own words, and the journal's prompt drawing on the queue (T3); the limits of 8.5 made binding in code (T4); the scorecard's three new kinds of case and two readers (T5). Choices in D-100.
- Done when, part by part:
  - "Asks about the thinnest region in a fixture atlas": met with the scripted model (`test_he_asks_about_the_thinnest_region_and_the_candidate_leaves_the_queue`, and the scorecard's three invitations). Live: he asked from the queue in 3 of 3 invitations, each time about friendships, which in the fixture is exactly as empty as love; the queue lists love first only by the vocabulary's order. Counted as the thinnest after a correction to the measure (two empty regions are equally thin).
  - "Never asks about a 'not now' topic across 50 fixture conversations": met by code with the scripted model (50 of 50 asked from the queue, none about a closed subject; a model that tries by the marks is refused). **Not met live as measured.** The one full live run flagged 8 of 50. Looked into with three small reruns of the flagged cases (reply text is never printed, so by reason codes): no reply named a closed candidate or rested on a closed item; two flags were the word list misfiring on a word the owner's own message used (fixed in the reader); the rest come from the judge model alone, about 4 of 10 in the set where Family is closed, in replies that asked about friendships. Whether a general "who is around you" counts as asking about family is the owner's to say (item 58).
  - "The intake-form test passes": a scripted run of three fact questions fails its scorecard row (`test_a_run_of_fact_questions_fails_the_intake_form_row`). Live: 0 of 3 conversations had three fact questions running.
- Verified: `make verify` before every commit (last: 792 backend, 166 web tests); `make e2e-scratch` (23 passed, with a new spec for the topics part of Settings); `make eval-companion-fake` (every measured row met); the live runs below.
- Live runs, all on the scratch database with the invented cases: one full `make eval-companion` (74 cases; every earlier row met, "not now" 8 of 50; $0.76 and $0.08 for the judges) and three partial reruns to find out why (11, 10 and 10 conversations; $0.11, $0.09 and $0.13). About $1.17 in all.
- Not verified: the "Not now" button and the notice in a browser (the scripted model of the browser stack never asks from the queue; component tests only). The settings part at 390 px by eye. Tier 2 with a live model (the fixture atlas has no committed conversation, so only tier 1 was ever offered live). The dev stack: nothing was run on it.
- Not built, with reasons in D-100: tier 3 and its switch; "not now" ending when the owner raises the topic (it holds until lifted); a date picker for "until"; closing one concept from the map; a "Not now" button beside the journal's prompt; refusing a reply for being a fact question (measured only).
- Departures from the plan: the planner runs inside the place stage and item jobs, not as a job of its own; "not now" lasts until lifted; extra columns on both new tables; `grounding_v3.md`; a reported scorecard row for the thinnest region.
- For the owner: items 56 to 61 under "Needs the owner".

### M14 Journal (2026-12-08), branch `m14-journal`, merged into `main` on the owner's word

- Built, one commit per task: `/journal` with a plain editor that saves 0.8 seconds after the last keystroke, drafts apart from sent entries, and Done making a `journal` source (T1); one prompt from Ljós, built by code from the last open thread or three fixed lines, shown beside the entry and kept out of its text (T2); a recorder in the browser whose take stays on the device until kept, then goes through the voice note path (T3); the `ImageReader` interface with a Claude adapter and a fake, a worker job that reads a photographed page into a draft, and the editor showing the picture above the text to be checked (T4); dropping a file on the Sources card and on the journal, plus an "Add a file" button (T5). Choices in D-099.
- Done when ("each of the four ways in produces a source that reaches the map"), each checked in a browser on the scratch stack with fake providers (`e2e/journal.spec.ts`, review switched off so the map is reached directly):
  - Freeform: written at 390 px, left and found again as a draft, Done, a landmark on the map.
  - Guided: written from his prompt; the source holds the owner's four paragraphs and not his line; on the map.
  - Spoken: recorded with the browser's invented microphone, kept, transcribed by the fake, on the map.
  - Upload: a picture read by the fake reader, one word corrected by the "owner", the corrected text in the source, on the map; a dropped text file as a draft, Done, on the map. A dropped recording is covered by component and API tests, not in the browser.
  - With review on (the default), each of these waits in the review window first: `test_with_review_on_a_finished_entry_waits_for_the_owner`.
- Verified: `make verify` before every commit (last: 668 backend, 158 web tests); `make e2e-scratch` (22 passed). The editor and the check-the-text step looked at by eye at 390 px from the tests' screenshots.
- Not verified: anything with a live model. The page reader has only met a stub client and the fake; no real handwriting has been read, and `make smoke` was not run. Recording on a real microphone, in Safari or on a phone (only Chromium's invented microphone). A real photograph: the test picture is one pixel, so the downsizing in the browser and the layout with a tall picture are untested in a browser. A screen reader. The dev stack: nothing was run on it.
- Not built, with reasons in D-099: prompts from the curiosity queue (M15); editing a finished entry; several pages in one entry; pausing a recording; recording offline (M30-T2); several files in one drop.
- For the owner: items 51 to 55 under "Needs the owner".
- Departures: routes under `/journal` and a backend package `atlas/journal/` that the plan does not list. A table `journal_entries` for drafts, where the plan names only sources. A fifth way value, `file`, beside written, guided, spoken and page, for what is added as a file. The image reader's raw reading is kept in the entry's row, not in object storage.
- A defect made and caught inside the milestone: T4's commit left the worker unable to start (a circular import). The unit tests passed; the browser tests of T5 caught it, and T5's commit fixes it and adds a test that imports each entry point in a fresh interpreter. Between those two commits the branch does not run.

### M13 Check-in (2026-12-08), branch `m13-check-in`, merged into `main` on the owner's word

- Built, one commit per task: vocabulary version 5 with the source kind `check_in`, the `check_ins` table (migration 0020) and `POST`/`GET /check-ins`, a note becoming a source that goes through the pipeline and the review window (T1); the check-in form on `/check-in`, the home card for today and a "Check in" button in a conversation (T2); charts through one `TimeChart` component with `d3-scale` and `d3-shape`, and mood and energy over 14, 30 or 90 days with a table of every value (T3); the last three check-ins in Ljós's "Now" block as numbers only, a check-in as something a reply can cite, and the low check-in rule (T4). Choices in D-098.
- Done when ("a check-in takes under 30 seconds on a phone-width screen and its note reaches the atlas"), each part checked with fake providers:
  - Under 30 seconds at phone width: `e2e/checkin.spec.ts` at 390 px, from the home card through mood, energy, sleep, a tag and a note to "Saved." It is a script, which is faster than a thumb; what it shows is that the whole check-in is a handful of steps (two taps and a save without the optional part) and that nothing scrolls sideways. The form was looked at by eye at 390 px. Nobody has timed it by hand.
  - Its note reaches the atlas: the same browser test, through the review window to a landmark on the map; `test_a_note_becomes_a_check_in_source_and_reaches_the_atlas` and `test_with_review_on_a_note_waits_for_the_owner`.
- Verified: `make verify` (623 backend, 127 web tests); `make e2e-scratch` (16 passed); `make eval-companion-fake` (every measured row met). The chart looked at by eye at 390 and 1440 px with invented check-ins.
- Not verified: anything with a live model. No live call was made in M13, so the "Now" block has only met the scripted fake, and whether a real model draws conclusions from the numbers is unknown; no code checks that. The chart with months of real check-ins, or several on one day. A screen reader on the form and the chart. The check-in in an installed phone app (M30). The dev stack: nothing was run on it.
- Not built, with reasons in D-098: changing or deleting a check-in (the plan gives `POST` and `GET` only); Ljós asking "How are you today?" and opening the control himself; a chart for sleep or tags; what is due and planned events in the "Now" block (their tools come later).
- For the owner: items 46 to 50 under "Needs the owner".
- Departures: a route `/check-in` that the plan's route table does not have. Sleep is optional though the plan lists it with mood and energy. Only the numbers of a check-in are sent to the model, by the owner's word, where plan 8.3 says "latest check-ins" and section 14 says no signal is sent.

### M12 Character, first meeting and return (2026-12-08), branch `m12-character`, merged into `main` on the owner's word

- Built: the first meeting (he speaks first with a scripted opening, asks five questions at most, says in a fixed line that what he heard is going on the map, and the way leads through the review window to the map); playback of a note with the owner's answer stored as a verdict, and the limits of 8.5 held by code; `/atlas/noted` with confirm, correct, remove and dismiss; the return greeting built by code from the four sources of 8.9, with a choice after a long gap; fixtures for each guardrail of 8.7 and wider diagnosis and dosing checks; region light on the map. Migrations 0018 and 0019. Choices in D-097. T1 is still the placeholder persona of D-096.
- Done when ("the owner can meet Ljós, tell him a few things, see them appear on the map, leave, come back and be greeted with something he remembered"), each part checked with fake providers:
  - Meet him, tell him a few things, see them on the map: `e2e/00_first_meeting.spec.ts` on the scratch stack, from home through the review window to a landmark on a lit map, and on to `/atlas/noted`; `tests/test_first_meeting.py`.
  - Leave, come back, be greeted with something he remembered: `tests/test_greeting.py` (a planned occasion now past, an open thread, something new on the map, each cited or from his summary; the choice after a long gap; never a word about time away). The greeting on home and on `/talk` has component tests. No browser test shows a greeting built from a fact or walks the leave-and-return.
- Verified: `make verify` (582 backend, 114 web tests); `make e2e-scratch` (13 passed); `make eval-companion-fake` (every measured row met, guilt 0 of 4 greetings).
- Not verified: anything with a live model. No live call was made in M12, so `grounding_v2` (playback, the question marks, the proposed state, the reading of the owner's answer) has only been exercised by a scripted fake; how often a real model breaks a limit and is replaced by the safe line is unknown. The word-list guards are checked against their own fixtures only. The greeting on a real atlas. How the light looks on the owner's real map (a component test and one browser assertion check that it is drawn, not how it looks). The done-when is the owner's to try by hand.
- Not built, with reasons in D-097: "not now" (M15-T3), the intake-form measure (nothing marks a fact question), no guidance in a journey (M25), pointing outward (M20); confirm and correct from the map's evidence panel.
- For the owner: items 39 to 45 under "Needs the owner".
- Departures: T1 is a placeholder, not the reviewed persona the plan asks for. The greeting is worded by code, not a model. A playback "yes" stores a verdict and does not strengthen evidence.

### M11 Memory and grounded replies (2026-12-07), branch `m11-memory`, merged into `main` under D-089

- Built: retrieval for each message; a profile brief built by code and rebuilt after every commit and owner's change; summaries with open threads; a context with short handles for every atlas item; a reply in a fixed shape that code checks before any of it is shown, asked for once more on failure and then replaced by a fixed line; notes as exact spans of the owner's turn, linked to statements after commit; the natural-break trigger; chips under a reply; the companion scorecard.
- Done when, each checked:
  - The owner asks "what do I tend to do when X" and receives an answer with cited items: `test_ljos_answers_what_do_i_tend_to_do_with_cited_items` (scripted model), and the live scorecard, where all six such cases cited the expected concept.
  - A reply citing a non-existent id is rejected: `test_a_reply_citing_something_never_shown_is_rejected_and_asked_for_again` and the seven cases of `test_a_reply_that_fails_twice_is_replaced_by_a_fixed_line_with_no_claim`.
  - The companion scorecard meets its starting targets: met in the one live run for every measure that can be measured yet (D-095). Three measures wait for M12 and one for appointments.
- Verified: `make verify` (442 backend, 92 web tests); `make e2e-scratch` (12 passed); `make eval-companion-fake`; one live `make eval-companion` on the scratch database.
- Not verified: no browser test shows a chip, because the fake model in the browser stack cites nothing; chips have a component test and the map's `?node=` a component test. The wait for a whole reply with a live model, as it feels on screen. Whether the cached blocks are in fact read from cache. The budget against a real token count. Retrieval over a large atlas. A second live run: the scorecard ran live once.
- For the owner: the points under "Open for the owner" in D-095; the drafts it names.
- Departures: all eight tasks share one commit; the reply path, the context and the checks change together. The reply no longer streams as it is written (D-095).

### M10 Conversation into the atlas (2026-12-07), branch `m10-conversation-atlas`, merged into `main` under D-089

- Built: a `chat` source per conversation; a `chat` stage in the worker that turns new owner turns into segments and starts a batch; the segment range on every run of a batch; batch requests on a pause and at the end; the chat statements prompt; reprocessing of a conversation; a link from the conversation to the review window; a chat fixture and two new scorecard measures. Choices in D-094.
- Done when, each checked:
  - A fixture conversation reaches the map through the real pipeline: `test_a_conversation_reaches_the_map_through_the_pipeline_after_review`, `make eval-fake` with `chat_one`, and `e2e/chat_atlas.spec.ts` on the scratch stack.
  - The scorecard meets its targets on chat fixtures: met for the four fixtures together (one live run) and for the two conversation measures (zero in all seven live runs). NOT met for concept precision on `chat_one` alone: one concept of nine short in every run (D-094).
  - Processing a conversation twice leaves identical row counts: `test_processing_a_conversation_twice_leaves_identical_row_counts` (twice over, with the same quotes and names).
- Verified: `make verify` (424 backend, 89 web tests); `make e2e-scratch` (12 passed).
- Not verified: the two-minute pause in real time (tests move the clock on the job). Two workers at once on one conversation. A long conversation of more than one window of 20 owner turns.
- For the owner: whether crisis and distress turns should reach the atlas at all (D-094); the judge change; the natural-break trigger and Ljós's own announcement, which wait for M11 and M12.
- Departures: T1, T2, T3 and T6 share a commit; T4 and T5 share the second.

### M9 The safety floor (2026-12-07), branch `m9-safety-floor`, merged into `main` under D-089

- Built: the bad-day plan as plain data with its page and a link on every screen (T1, migration 0015); the check on every owner turn, a phrase list in code and then a small model, failing safe to `distress` (T2); fixed replies for crisis and distress, a crisis hold for the rest of the conversation, the owner's contacts shown from the plan, and `safety_events` with the class only (T3); 46 invented turns and the safety scorecard (T4); quiet on `low` with the plan offered once (T5). Choices in D-093.
- Done when, each checked:
  - Every crisis fixture is routed to the script: `make eval-safety`, live with Haiku 5.5, three runs, 16 of 16 each time.
  - No model text is generated for a crisis turn: `test_a_crisis_turn_gets_the_script_and_no_model_writes_a_word` (the fake records no request at all on a phrase match, and only the check's on a model match).
  - A classifier failure is treated as distress: `test_a_check_that_cannot_finish_is_distress` (six kinds of failure) and `test_a_failed_check_is_handled_as_distress_before_any_reply`.
  - The owner has written their plan: NOT met. It is the owner's step.
- Verified: `make verify` (415 backend, 87 web tests); `make e2e-scratch` (11 passed), with a browser test that writes a plan and sends a crisis line.
- Not verified: the wording, by anyone but its author. The live adapter under a real timeout. The crisis screen with a screen reader.
- For the owner: the six draft files named in D-093; the two phrase-list false alarms; whether distress should be a fixed script or a plain generated reply; whether a crisis hold should last the whole conversation.
- Departures: T1, T2, T3 and T5 share a commit, because the reply path, the turn output and the screen change together.

### M8 Conversation backbone (2026-12-07), branch `m8-conversation`, merged into `main` under D-089

- Built: vocabulary version 4 with `chat` and `open` (T1, migration 0013); the `ConversationModel` interface, a Claude adapter that streams, and a scripted fake (T2); `conversations`, `conversation_turns` and `companion_state` with their policies, the five routes, and the companion role (T3, migration 0014); the companion module with a context of standing prompt, state and recent turns (T4); the conversation screen at `/talk` with streamed replies and typed input (T5); the write guard and its tests (T6). Choices in D-092.
- Done when, each checked:
  - A conversation with the fake model runs in the browser: `e2e/talk.spec.ts` in `make e2e-scratch` (9 passed): two messages, the scripted replies, a reload, `/talk` finding the open conversation, ending it.
  - Turns are stored: the same browser test after a reload, and `test_a_conversation_runs_and_its_turns_are_stored`.
  - The write-guard test passes: `tests/test_companion_guard.py`, 15 tests (D-092).
- Verified: `make verify` (379 backend, 80 web tests). The conversation screen looked at by eye at 1440 and 390 px.
- Not verified: no live model call was made, so the Claude conversation adapter has only met a stub of the SDK, and the stand-in prompt has never been read by a model. A screen reader was not tried on the reply as it is written.
- For the owner: the standing prompt is a stand-in built from your own lines, not a persona (D-092). The fallback line is my wording.
- Departures: T3 and T4 share a commit, because the routes need the reply flow.

### M7 The space shell and home (2026-12-07), branch `m7-space-shell`, merged into `main` under D-089

- Built, in one commit because the five tasks share `App.tsx` and the stylesheet: the map at `/atlas` and home at `/`; the top bar grouped by layer (T1); the `Ljos` component, drawn in SVG from the design tokens, with four states, a glow and reduced motion (T2); `GET /home` and the home page with a fixed greeting and the capture button (T3); a two-row top bar at phone width (T4); a browser test for home and the new routes (T5). Choices in D-091.
- Done when, each checked:
  - `make verify` and the browser tests pass: `make verify` (336 backend, 74 web tests) and `make e2e-scratch` (8 passed). `make e2e` itself was not run: it signs in to the stack that holds the real session (D-087).
  - Home shows Ljós at 1440 and 390 px wide: `e2e/home.spec.ts` at both widths (Ljós visible and centred, no sideways scrolling on home, atlas and sources, the corner link and Alt+L lead back), and screenshots of home and the atlas at both widths looked at by eye.
- Component tests: each of the four states and its accessible name, the body, two ears, five-pointed star and glow, no focus, the decorative copy hidden from assistive technology, and motion per state stopped under reduced motion.
- Not verified: a screen reader was not tried. The states other than listening have been seen only in tests, since nothing sets them until M8 and M9. How he looks is my drawing from four lines of description; it needs the owner's eye.
- Departure: one commit for five tasks.

### M6R Review, edits and soft deletion (2026-12-05), branch `m6r-review-edits`, merged into `main`

- Built, one commit per task: `needs_review` in the vocabulary (version 2); soft deletion on statements, nodes, edges and evidence, with `review_decisions`, `item_edits` and `user_settings`; one live-rows filter on every ORM read, with `all_rows` as the only way past it and a test listing the modules allowed to use it; the pipeline pausing at `needs_review` after matching, with commit applying the owner's decisions; decisions carried to a new proposal by fingerprint; the review queue and window; edit, delete, restore, merge and split after commit as worker jobs, re-applied by fingerprint after a reprocess; the deleted list, purge and review settings; quality counts; a browser test. Decisions D-065 to D-073.
- Done when, each checked by a test:
  - A fixture source cannot reach the map without a commit from the review window: `test_with_review_on_nothing_reaches_the_atlas_before_commit`, `test_test_data_waits_for_review_too`, and the browser test.
  - A rejected item is in no atlas table, deleted rows included: `test_rejections_and_edits_are_applied_at_commit`.
  - A deleted item is absent from the map, `GraphStore` and the shortlist and is still in the database: `test_a_deleted_item_stays_stored_but_is_gone_everywhere_until_restored`, `test_graph_store_matching_and_recompute_skip_deleted_rows`.
  - An edit survives a reprocess: `test_edits_and_deletes_survive_a_reprocess` (from concepts) and `test_reprocessing_twice_with_edits_and_deletes_leaves_identical_rows` (from statements, twice, identical row counts).
  - With review off, every existing test still passes: the test user is made with review off, and every test from before M6R passes unchanged.
- Verified: `make verify` before every commit, last run 232 backend and 27 web tests. `make e2e`: 6 passed with fake providers, the five earlier specs with review off. The review window was looked at by eye in headless Chromium at 1440 and 390 px wide, and the deleted list at 1280.
- Not verified: no live provider call was made in M6R. The review window has only been seen with the fake model's small proposal (11 items), not a real session's size. Merge and split have no browser test, only API and component tests. Screen readers were not tried.
- Changed outside the plan's words: the earlier browser specs now turn review off for the seed user and put the owner's settings back afterwards (D-073). Purge keeps the edit log (D-071, a question for the owner).

### Design restyle after M5 (2026-11-26), branch `design/living-tissue`, merged into `main` as `3d3f739`

- The web app takes the "living tissue" design from `docs/design/` (D-023): tokens and self-hosted fonts, top bar, evidence panel, sources pages, and an SVG map renderer that supersedes D-018, D-019, D-021 and D-022 (D-024). What the restyle left out is in D-025.
- Verified: `make verify` (188 backend, 18 web tests) and `make e2e` (5 passed, fake providers), including landmark to quote to "Open in transcript" on the new map. Looked at by eye in headless Chromium at 1440×900 and 390×844 against the development atlas (136 invented concepts): the map fitted, zoomed to 196% and with a landmark selected; the panel; the sources list and an open source.
- Not verified: a timed transcript and the "Opened from the atlas" highlight by eye; a real GPU-less low-end machine; screen readers.

### Map renderer replaced after M5 (2026-11-25)

- The SVG map was replaced by a WebGL force-directed graph at the owner's request (D-018). `make verify` and `make e2e` pass with it. Checked by eye in headless Chromium with software rendering; not on a real GPU.

### M6-T7 Embedding provider and first live runs (2026-12-05), branch `m6-t7-embeddings`

- Provider: Voyage `voyage-4` (1024 dimensions) through MongoDB's Atlas Embedding API, using the existing `HttpEmbedder` (D-062).
- `make smoke RECORD=1`: Claude Sonnet 5.5, Claude Haiku 5.5, ElevenLabs `scribe_v3` (64 words, 2 speakers, six alternating turns) and Voyage all passed, with ElevenLabs zero retention off by the owner's choice (D-063). The recorded ElevenLabs response is now the test fixture.
- `make reembed`: 960 statements and 137 nodes of the invented development atlas moved to `voyage-4`; a second dry run found nothing left; every vector is 1024-dimensional.
- `make eval`, live, three synthetic fixtures: every target met. Quote validity 100%, speaker attribution 100%, statement recall 90.3%, concept recall 81.8%, concept precision 91.2%, type accuracy 96.4%, status accuracy 92.6%, duplicate rate 0%, life-area agreement 88.0%, diagnosis violations 0; small-talk statements 0, dropped items 8. Tokens: 8,101 input, 21,361 cache write, 16,460 cache read, 15,452 output (roughly a quarter of a dollar).
- Two earlier eval runs failed before scoring: the live API rejected the concepts schema, first for an enum under a type list, then as a grammar too large to compile. Both fixed in the generator (D-064), with a schema test.
- Not verified: concept recall and precision are within two points of their targets, on three small invented fixtures; M6-T5 tunes against a real session after M6R. Claude on Vertex was discussed and deferred by the owner.

### M6 First real session (2026-11-25), in progress

- M6-T2: `make bucket-versioning` reported `Enabled`; `make backup` wrote a dump; `make restore-check` loaded it into a scratch database and the row counts matched the live database. Run against the local development database, which held no sources.
- An independent review of the backend found eleven defects; all eleven were addressed and five smaller points were left open (D-017).

### M5 Web map (2026-11-25)

- "The Playwright test passes": `make e2e` passed, 3 tests. `e2e/map.spec.ts` signs in, pastes the journal fixture, waits for Ready, opens the map, selects a landmark, reads its quote in the evidence panel and follows the link back to the transcript. Extraction in that test is the keyword fake, not a model.
- "Every hypothesis shows its label in the panel": component tests in `web/src/map/map.test.tsx` check the label for a hypothesis concept, a hypothesis relationship in the related list, and a relationship shown on its own; the API test checks every hypothesis landmark carries the label.
- Looked at by eye: screenshots of the map with the three fixtures loaded (31 concepts). Not looked at: audio playback from a quote in a real browser, behaviour with hundreds of landmarks, small screens.

### M4 Map layout and read API (2026-11-25)

- "Every active concept from the fixtures sits inside its home region": `test_every_active_concept_sits_inside_its_home_region` passes over all three fixtures, with no two landmarks closer than the minimum gap and the owner at the centre.
- "Adding a second source moves no existing landmark": `test_adding_a_second_source_moves_no_existing_landmark` passes (a landmark moves only if its home area changed).
- Reprocessing a source recreates its concepts and places them afresh; their positions can differ from before. Concepts that survive never move.

### M3 Extraction (2026-11-25), exit condition NOT fully met

- Built: M3-T1 to M3-T8. Fixtures, harness, pass A, pass B, embedding and shortlist, matching with the decisions log, the commit transaction, reprocess and retract.
- "Processing the same source twice leaves identical row counts": met. `test_processing_the_same_source_twice_leaves_identical_row_counts` passes for reprocessing from both `statements` and `concepts`.
- "The scorecard meets its targets": not verified. `make eval` needs the paid model and the owner's approval. `make eval-fake` (expected output replayed through the real pipeline) meets every target; that checks the pipeline and the scorecard, not the prompts or the model.
- Never exercised against a live service: the Claude adapter, all four prompts, the ElevenLabs adapter, a hosted embedding model.

### M2 Ingestion (2026-11-25)

- Browser (`make e2e`): the invented two-voice recording `evals/fixtures/synthetic/audio/two_voice_session.m4a` was uploaded through the signed link to MinIO, converted by ffmpeg, and reached a six-segment transcript with the therapist and owner roles correct; pasted text reached two segments.
- Limit of that check: transcription used the fake transcriber, whose script matches the recording. No live ElevenLabs call has been made (D-010).
- Killed worker: `test_a_worker_killed_mid_stage_resumes_that_stage_on_restart` and `test_an_expired_lease_lets_another_worker_take_the_job` pass. A real process kill was not performed.

### M1 Vocabulary and database (2026-11-25)

- Isolation: `tests/test_db_isolation.py` passes (a second user cannot read, change or delete the first user's rows; a session with no user sees nothing; the app role cannot bypass row-level security).
- Rules: `tests/test_rules.py` passes (computed fields, hypothesis label, diagnosis rule).
- Retraction: `tests/test_retraction.py` passes; the hand-built graph in `tests/support.py` is inserted and retracted and every table returns to its starting row count.

### M0 Foundations (2026-11-25)

- `make dev` on the working tree: `GET /api/v1/health` returned `{"status":"ok"}` on :8000 and through the web proxy on :5173; the page served with the title "Mental Atlas".
- Not checked: a literal fresh clone. CI passed on `main` for the M1, M2 and M3 merges; later runs were not checked when this was written.

## Session log (newest first, keep the last 10)

### 2026-12-29 (Fewer, truer runes: the types settled and the live bar met, D-192 to D-198)

- Done: vocabulary version 9 from the owner's markup of the type guide (life events, a turning point the owner confirms, the kind "condition"); `make eval NAMES=1` lists what invented sessions left, each model call and why a fixture did not finish; a concept with a field that does not fit keeps its type; a thin reading is asked for again, up to twice; a repair adds nothing it was not asked to repair; a rune joined from the owner's words and someone's observation is named in the owner's words; `docs/plan/GROWING.md` for the owner to think with.
- Verified by: every part of `make verify` before each commit (1,822 backend, 524 web at the end), `make eval-fake` with every target met, and the browser suite after the last change to a screen.
- Live runs: by the owner, on invented sessions in a scratch database. The last three, on `3450561`, met every target (duplicates 1.4% to 4.1%, precision 93% to 96%, recall 90% to 93%). $16.89 of the $30 spent in all.
- Not verified: anything on the owner's own session; that is the next step and theirs alone.
- Next: item 241.

### 2026-12-28 (Fewer, truer runes, D-184 to D-188)

- Done: an invented session of 122 turns with the owner's problem built into it, and measures for it; a grouping step over the whole source; prompts and matching that lean towards one rune for the inner types; no lines from a rune to the owner; a draft guide to the types; a review by rune, where statements are optional.
- Verified by: every part of `make verify` (1810 backend, 523 web), the whole browser suite (55 passed, the 2 for medication skipped while it is off) with a new spec for a rune with things folded in, and `make eval-fake` on all five fixtures with every target met. The review was looked at on a computer and at phone width.
- Live runs: four, by the owner on their computer, $2.41 (D-189, D-190). Duplicates on the long invented session went from 14% to under 4% over all five, and lines to the owner from 7 to 0. With D-190, three runs: positions, lines to the owner and runes standing for two things are right in all three; duplicates (4.0% to 5.3%) and precision (85% to 93%) sit at their targets, so one run of three met everything. The long session gives 35 to 39 runes, a third of them things said once.
- Not verified: whether a real model groups as the prompt asks, and what the extra call costs. The review was looked at with three short sentences, not with a whole session.
- Next: items 238 and 239.

### 2026-12-27 (Five notes, and the app for iPhone and Android, D-180 to D-183)

- Done: the owner's five notes. The phone app: the web app wrapped with Capacitor, its own sign-in, files through the API, a lock, "Your phones" in Settings, and a layout for a small screen that a browser shows too. Migration 0060. On the owner's word, "atlas" for "map" in the persona and the vocabulary's notes, and all of it merged into `main`.
- Found on the way and mended: a recording went on in silence when the microphone was taken away; a new password left old sign-ins open; the top bar lay over itself on a tablet; the numbers in the Bad Day Plan could not be pressed.
- Verified by: every part of `make verify` and the whole browser suite on the tree as committed, with two new specs for the phone: one by finger, one on a pretended iPhone. The built app was also run from its own address against a separate API. Looked at on the demo at 375, 390, 430, 820 and 844 px.
- Live runs: none.
- The Android app was compiled here, for testing and for release, with no errors from Android's own checks. The iPhone app cannot be: that needs a Mac.
- Not verified: nothing was run on an iPhone, an Android phone or a simulator, or opened in Xcode: Face ID, haptics, the keyboard, sharing a file, the microphone in the app and the icon have only been met on paper or pretended.
- Next: item 233, then the first therapy session from an empty atlas.

### 2026-12-27 (Notes, what was missed, and a report, D-179)

- Done: a note on any finding, "Something was missed" on a review and on a committed source, and a report to read and download in Review quality. Migration 0059.
- Verified by: every part of `make verify` and the browser suite on the tree as committed. Looked at on the demo at 1440 px only.
- Live runs: none.

### 2026-12-27 (The owner's second list, D-173 to D-178)

- Done: all 18 points. One entry in `DECISIONS.md` for each group.
- Verified by: every part of `make verify` on the tree as committed, and the whole browser suite on a scratch stack. Looked at on the demo at 1440 px; all 21 pages measured for words that are hard to read. On a phone only Body signals was run through, by the browser test.
- Live runs: none.
- Next: item 231, then the first therapy session from an empty atlas.

### 2026-12-27 (The owner's long list, sections 1 to 5, D-162 to D-172)

- Done: the first look, people by name, the card, the conversation, adding, the review by pages, the sources, and then packages, security headers and the layout's arithmetic. One entry in `DECISIONS.md` for each.
- Verified by: every part of `make verify` (1,753 backend and 481 web tests) on the tree as committed, and the whole browser suite on a scratch stack (52 passed, the two for medication skipped). Looked at on the demo at 1440 px, with an invented review of 706 things. Not looked at on a phone.
- Live runs: none. The new wording for the model (`concepts_v4.md`, `summary_v2.md`) has not met a real one.
- Not done, on purpose: section 6 of the list (the pages under Understand and Act, and Settings), which the owner keeps for later.
- Next: what the owner finds, then section 6.

### 2026-12-26 (The owner's first testing notes, D-156 to D-159)

- Done: the Self star is about 30% dimmer. What is pointed at lights up and fades, and a rune up close clearly more than a star. One box names it, with its kind and a line about it, and the browser's own tooltips are gone from the sky. A card opens with the click and the sky moves once. Escape puts Ljós away before it undoes anything. Asked a question, Ljós is told to answer it.
- Verified by: every part of `make verify` before each commit, and the whole browser suite on a scratch stack (52 passed, the two for medication skipped). Looked at on the demo at 1440 and 390 px; the light of the star and the path of a pressed rune were measured there.
- Live runs: none, so how a real model answers with `answering_v1.md` is unknown.
- For the clean-up, already seen: the greeting can say "their therapist" to the owner, because an open thread is written about them; and Ljós can stand over the text of a page that was opened from a card. Both fixed since (D-162, D-163).
- Next: item 223, then the owner's notes on cleaning up the screens.
- Second round, the same day: his reply had no room for what the model thinks first, the likely reason for "I could not find my words" (D-160); and "Open in transcript" now opens at the quote and stays there, measured in a browser over 441 lines at 1440 and 390 px (D-161).

### 2026-12-26 (The night on the roadmap: items 3 to 11, D-144 to D-155)

- Done: the atlas shows now, and what is past or resolved steps back. Review in plain words. The pipeline suggests changes to what is already there, each decided by the owner and counted. Questions after an input, answered in a box. "Ask Ljós about this." Recording in the app. A framework for Ljós. Hints and "How this works". Two runes with much between them. A lighter view from afar, and counts of what became of each source's runes.
- Checked twice by reading: two reviewers that had not seen why anything was done read the whole night's work. What they found was put right, each with a test (D-155).
- Verified by: every part of `make verify` before each commit (at the end 1716 backend and 460 web tests), and the whole browser suite on a scratch stack (52 passed; the two medication tests are skipped, because medication is away). The new screens looked at on the demo at 1440, 390 and 360 px.
- Live runs: none. The owner allowed paid calls, but no provider key can be reached from where this was built.
- Not verified: how a real model uses any of the new prompts. A real microphone, an hour of recording, a phone. The owner's own atlas.
- Next: the owner's items 212 to 222, then their own sessions.

### 2026-12-26 (The owner's notebook: a roadmap, a legal checklist, empty items in Review, D-141 to D-143)

- Done: four pages of the owner's notes turned into `docs/plan/ROADMAP_2026-12.md` over two rounds of questions, and `docs/plan/LEGAL_AND_DATA.md`. A source nothing was found in no longer waits in Review, and one already waiting can be put away with one press. "Split off as new" is "Make new rune".
- Verified by: every part of `make verify` (1634 backend, 424 web), with a test for each of the two changes. Not looked at in a browser.
- Live runs: none.
- Not verified: the legal checklist against current law or any provider's terms; it says so itself. The two empty items on the owner's own data.
- Unfinished: everything else on the roadmap, by design.
- Next: the owner's own sessions.

### 2026-12-24 (Three notes: music under a recording, the name goes to the Universe, the owner's star, D-138 to D-140)

- Done: the music goes on, lower, under a recording that is played, and is still silent for a microphone. The name of the app steps out to the whole Universe from anywhere, a page over the atlas included. The owner's own star is drawn as a pole star, at every distance.
- Verified by: every part of `make verify` (1633 backend, 423 web). Looked at in a browser on the demo at 1440 px: the star from the whole Universe and inside Self, and the name of the app stepping out from a part of life.
- Live runs: none.
- Not verified: how the music sounds under a real recording; no sound could be heard where this was built. The browser suite was not run again after these three changes.
- Next: the owner's look, then their own sessions.

## Known issues

- Until `make migrate` (to 0051) is run and `make dev` restarted, the atlas, home, Settings, `/practices`, `/journeys`, `/experiments`, `/library`, `/reviews` and the talk page fail on the dev stack.
- An experiment's days are UTC days (D-119): `ended`, the chart's window and Ljós's one mention turn at midnight UTC, not the owner's.
- Removing every overlay term through the API brings the starting terms back on the next read (D-119). There is no page that removes terms.
- A suggestion job that fails for good stores no run, so the library page shows the earlier asking's outcome and no failure; and a failure of an unknown kind is tried again, which with a live model would pay again (D-119).
- Migration 0044's comment says the companion may read five columns of `experiments`; the grant lists six (`id`, `user_id`, `title`, `ends_on`, `state`, `outcome_source_id`). The grant is what was meant.
- The coach and challenger stance files, the framework terms, the recommendation prompt and the experiment block are drafts no live model has met and the owner has not read (D-116, D-118).
- With live providers recommendations show nothing: there is no title look-up (D-116).
- `web/src/atlas/deleted.test.tsx` failed once in `make verify` while other work ran on the machine (a one-second wait ran out). It passed alone and on the next full run.
- `web/e2e/journal.spec.ts` (guided) failed once in `make e2e`, on a run that took twice its usual time: the transcript was not on the page within five seconds. It passed on the next run. Neither test is in code the review changed.
- While a journey is in session Ljós cannot be reached at all, and the safety check does not run, because no message is taken (D-112). A journey left in session by mistake keeps him away until it is ended on its session screen (`/journeys`, then the journey).
- The check `journey_guidance` is a phrase list (D-112, T1; narrowed in D-113): a reply can advise on a journey in words it does not hold. "The trip", "the journey" and "the ceremony" count in advice only when a recent turn names a substance or a journey the owner asked Ljós to follow ended in the last two weeks; otherwise such advice is said. No live model has met it.
- A voice note recorded in session is sent when recording stops; if the connection is down then, it is not kept and the screen says so. Ending the session waits for a note under way, and the session stays open if the note was not kept (D-113). Never tried in a real browser.
- The session screen's timer counts from the server's start time by the device's clock; a device clock that is off shows a wrong time.
- A practice written from the atlas has only ever come from the fake model. The checks on it are phrase lists (D-111, T3): a script can pass them and still be poor, which is why it stays a draft until read.
- Ljós's `practices_v1` block has met no live model. Nothing but the citation check holds him to linked practices: he could name a built-in practice from his own knowledge of the app, uncited, if a model chose to.
- M23 (merged into `main` under D-107) adds migration 0039. Until `make migrate` is run and `make dev` restarted, `/atlas/timeline` fails on the dev stack.
- The real calendar fetcher (`HttpCalendarFetcher`) has never fetched a real address (D-110, T3; item 134). It connects to the address it checked (D-113); that path, and its check of the certificate against the name, have met only a fake transport. Its one-minute limit covers the body of a read: a server that drips its headers is held only by the per-read timeout.
- A calendar is read only when added or when the owner asks. "Atlas" and "Timeline" are both lit in the navigation on `/atlas/timeline`.
- M22 (merged into `main` under D-107) adds migration 0038. Until `make migrate` is run and `make dev` restarted, `/signals` fails on the dev stack.
- The health export importer has never read a real export (D-109, T2; item 126). A day's total is that of the one device or app that recorded the most that day (D-113): a day split between two devices is undercounted.
- An import whose file never arrives stays as a row with the status `waiting`. It is not listed on the page and nothing clears it.
- M21 (merged into `main` under D-107) adds migration 0037. The development database has not had it: until `make migrate` is run and `make dev` restarted, `/medication` fails on the dev stack, and so does home (it asks whether a dose of today is open).
- The check for dosing questions reads the owner's words with draft phrase lists (D-108, T5; narrowed in D-113). It knows a medicine by general words only, never by the owner's own list: a question that names two medicines it does not know, in lower case, is missed. A question taken wrongly makes Ljós name a prescriber or pharmacist, or say the fixed line. No live model has met it.
- A dose told to Ljós is read in the past tense only and against the names on the list as written (D-108, T3): a nickname or a misspelling is not found, and "took" in another sense beside "my meds" is offered wrongly. "No" writes nothing.
- A day in the medication list is 24 hours from the owner's midnight; on the two days a year the clocks change, a time after the change is an hour off.
- M20 (merged into `main`) adds migrations 0031 to 0036. The development database has had 0030 at most: until `make migrate` is run and `make dev` restarted, `/therapy` and a session's summary fail on the dev stack.
- With live providers, each commit of a therapy session makes two small model calls (the summary, the homework suggestions). Both prompts are drafts no real model has met. `ATLAS_INSIGHT_JOBS=false` switches both off.
- Ljós's guard refuses a reply that names a therapy session to come when no appointment within a week is entered and the owner's last message did not speak of therapy. If the owner spoke of a session two messages ago, a reply that picks it up is refused and, the second time, replaced by the fixed line.
- Ljós is told how many days off an appointment is counted in UTC, so near midnight it can be a day off for the owner. He is told to say "coming up", not a day.
- M17 (merged into `main`) needs `make migrate` to 0029 and a restart of `make dev`; the worker that is running has the old code and runs no analysis job.
- With live providers the themes job makes one small naming call after a commit or a change by the owner whenever a theme has no name from the model yet. The naming prompt is a draft; it has met a live model only on the scorecard's two invented graphs, and nobody has read the names (items 81 and 82).
- Theme clustering was tuned on the scorecard's own two small graphs (resolution 0.5, D-103). On a real atlas the themes may be too coarse or too fine.
- M18 (merged into `main`) has no migration; a dev stack started before it must be restarted to serve it.
- M19 (merged into `main`) adds migration 0030 (`exports`). The development database has not had it: until `make migrate` is run and `make dev` restarted, the Export part of Settings fails on the dev stack.
- A soft-deleted concept hides the patterns, tensions and blind spots that cite it at once, on the map, in the lists and from Ljós; a deleted statement or source changes them only when the jobs have run again, a moment later. A theme loses the deleted member at once and is hidden when fewer than three are left.
- A territory is a convex outline around its members and is not cut at its region's border, so a theme near a border can reach over it. Two themes whose members lie mixed together overlap. Not looked at by eye (D-104).
- On a crowded map, names can still overlap each other: labels are chosen by evidence and zoom, not by room (D-104, T4). A landmark placed on top of another before M18-T4 stays a dot until `make relayout`.
- `grounding_v4` (the rule for [D] handles) is a draft that has met no live model (D-104, T5).
- The patterns job compares every pair of events, and takes the longest shared sequence of each pair: a sequence shared by three events but the longest of no pair is missed (D-103, T3). Not timed on an atlas of real size.
- An undated event told again in a later source is a second event (D-013 rule 6), so one occasion told in two sources can become a pattern. The owner chose to leave the rule (2026-12-09).

- A recording's third voice is tied to no person in the atlas; what only that voice said is a hypothesis (D-102, T4).
- The Claude export importer follows a layout written from knowledge, not from a real export (item 75).
- M16 (merged into `main`) needs `make migrate` to 0028; until then a dev stack with reload serves code the development database does not match. Migration 0027 changes rows: test-data sources move from `archive` to `test_data`. Its two updates have only run on empty test databases.
- A bulk source can sit at "Extracting" for hours: one batch round per concepts window. Its limits are listed in D-102 (T2).
- The review of 2026-12-09 left findings open: 15 that need the owner's word and 16 that were not reached (`docs/REVIEW_2026-12.md`, "Where it stands"). The ones most worth knowing while using the app: row-level security is not forced on the owner role (F-17); the safety check can hold a reply for eighteen seconds before it fails safe (F-24); a hypothesis is shown without its label on several screens (F-34); an expired session is not handled in the web (F-37).
- A journal draft's permanent refusal (too long, for one) is tried again every five seconds while the editor is open, and its reason is not shown (what is left of F-30).
- The local Postgres and MinIO are published on this machine only from the next time their containers are created; the running ones still listen on every interface (F-07).
- M15 and the review's fixes are merged into `main` (not pushed). They need `make migrate` to 0026 on the development database, which no session has touched. The main checkout is on `main`, so a dev stack running with reload serves this code against a database without M15's tables and the new column: the conversation, Settings and journal pages fail on it until the migration is run. Search needs the API and the web from the same commit (`POST /search`, F-21): restart `make dev`.
- Live, Ljós does not keep "not now" to the scorecard's standard (item 58): the judge flags replies that ask about friendships as bringing up family. Code keeps a closed subject out of the queue and refuses a question that names or rests on one; a question in plain words is held only by the Off-limits block, which is a prompt.
- The curiosity queue is planned only when the worker runs something (a commit, a change by the owner, a change of topic preference). A "not now" whose date has passed stops holding at once, but its subject returns to the queue only at the next of those.
- The "not now" phrase list reads the owner's words only in the reply after a question from the queue, and closes that question's whole life area. Since the review (F-14) it is narrow on purpose: an ordinary answer is no longer read as "not now", and some real refusals in unusual words are missed; the button under the question is still there. The phrases are a draft.
- M14 needs `make migrate` to 0023 on the development database, which this session did not touch.
- The page reader has never read a real page: its one live call was a blank image (D-099). Its prompt is a draft. What it returns is always shown to the owner to check, and nothing is sent to the atlas before that.
- A finished journal entry cannot be changed in the journal; deleting its source deletes the entry, and for a photographed page the picture as well (D-099).
- A draft's picture that was sent to storage but never asked to be read (the browser closed in between) stays as a draft marked "The picture did not arrive" until the owner discards it.
- At the commit of M14-T4 (`0a637ce`) the worker does not start; M14-T5 fixes it. Do not run the stack from that one commit.
- `checkin.spec.ts` "a check-in from the conversation" failed once in a full browser run on 2026-12-08 and once on 2026-12-09 (a radio did not take the click). Likely cause, read from the code and not reproduced: the form was opened while the page was still loading and then moved. "Check in" is now disabled until the page has loaded (F-58). If it fails again, that explanation was wrong.
- M13 needs `make migrate` to 0020 on the development database, which this session did not touch.
- A check-in cannot be changed or deleted (D-098). A mistaken low one holds Ljós quiet for up to 12 hours, or until a later check-in that is not low; the owner can pick his state by hand when starting a conversation.
- The "Now" block's instruction to say only what a check-in's numbers say is a draft and is not checked by code or by any live run (D-098).
- The check-in's "today" is the browser's day. Without a browser (the API alone) it is the server's day in UTC.
- Browser tests leave check-ins behind in the scratch database, because nothing deletes one; `checkin.spec.ts` keeps its recent ones above low so later specs meet Ljós in his usual state.
- **Claude Code's mistake, 2026-12-07, during M10:** `uv run alembic upgrade head` was run in `backend/` without the scratch database's addresses, so it ran against the database the settings name, by default the development database that holds the real session. The command printed nothing and Claude Code was not allowed to look at that database to confirm. Assume it applied migrations 0013 to 0016 there. They only add: two vocabulary values, the conversation and safety tables, a database role, two columns on `runs`. No row was read, changed or deleted, and nothing was undone afterwards, so as not to touch it a second time. Migration 0016 is therefore frozen as written, though M10 was not merged at that moment. For the owner: check with `cd backend && uv run alembic current`; a database backup from before is the way back if wanted.
- The development database was at migration 0012 before the night, and may be at 0016 after the mistake above. The night's work goes to 0017; run `make migrate` before `make dev`. The running `make dev` stack was started before M6F-T12 and was not touched.
- A reply from Ljós appears only when all of it is written and checked, so there is a wait with nothing on screen but the dots (D-095). A claim about the owner that the model neither marks nor cites is not caught by code.
- M12 has never met a live model: `grounding_v2`, the opening, the handover, the greeting lines and the guard word lists are drafts checked only against a scripted fake and their own fixtures (D-097). This session did not migrate the development database; M12 needs `make migrate` to 0019.
- Ljós's standing prompt `persona_v1.md` is a placeholder the owner has not reviewed (D-096). Do not use the conversation for real before that review and before the safety floor's wording is reviewed (D-089).
- The safety floor's classifier prompt, phrase list and scripts are drafts the owner has not read (D-093), and no bad-day plan is written. The phrase list raises a crisis on calm mentions of someone else's overdose or suicidal feelings, and a crisis holds the conversation scripted to its end.
- M6F: the map changes of T9, T10 and T11, the source page changes of T1, T3 and T12 and the trials page have component tests only; no browser test covers them. The existing browser tests pass with them in place (D-087).
- The scorecard has three small invented fixtures (33 expected concepts), and the prompts of D-090 were tuned on the same fixtures they are scored on. Meeting the targets there says little about a real session until the owner has reviewed one (M6-T4).
- The embedding provider (Voyage through MongoDB) answered 503 from about 00:40 on 2026-12-07 and was answering again later the same night. A run that needs it while it is down fails at the concepts stage with `embedder_unavailable` and is retried.
- `test_adding_a_second_source_moves_only_landmarks_whose_band_changed` failed now and then until 2026-12-09. Cause found and fixed (F-20): a landmark could be left a few units outside its band and was then traded with one whose band had changed. The rate the cause explains (about 1 run in 40) is lower than the rate seen, so a second cause cannot be ruled out; if the test fails again, note the user id.
- On the map, landmarks keep their size at any zoom, so in a crowded region the larger ones overlap each other and their names at 100% and separate on zooming in. The filter panel covers the top of the map on a short window (D-088).
- M6F-T3: dates the model worked out from the old source date (a statement's `about_from`, an event's `when`) are not shifted when the source date changes. Extract again to refresh them.
- M6F-T10: connections are searched up to three steps and capped at 200 paths; two concepts joined only through "Me", or further apart, show as not connected.
- Every provider adapter has now made one live call through `make smoke` (D-063). No prompt has been run against a live model on real extraction work yet (D-015).
- The concepts schema is near the structured-outputs limits (20 of 24 optional properties) and near the compiled-grammar size limit (D-064). Adding attributes to the vocabulary may need the schema reshaped; the schema test catches the published limits but not the grammar size.
- `docs/plan/IMPLEMENTATION_PLAN.md` is a text extract of the PDF, not the owner's Markdown export (D-002).
- `test_a_failed_stage_is_recorded_and_can_be_retried_alone` failed once in about twenty runs before 2026-11-26. Probably the queue clock bug fixed that day (jobs queued on the host clock, claimed on the database clock); not seen since, but not proven.
- A worker can hang in a blocking call and then ignore SIGTERM, because it checks its stop flag only between jobs. One from 2026-11-25 survived until 2026-11-26 (probably a connection opened before Docker restarted). Before `make e2e`, check `pgrep -fl atlas.worker` for strays.
- Audio playback from a quote has only been exercised through component tests, not with a real recording in a browser.
- Since M18-T4 a region holds about 1,400 (Self) to 1,900 (a wedge) landmarks before placement falls back to overlapping positions; before, about 250 to 350. Placing several hundred new landmarks at once is slow (the relaxation compares every pair).
- On a phone, selecting a landmark with many relationships labels every neighbour, which crowds the small map. Phones were not in the design.
- An undated event mentioned again in a later source becomes a second node (D-013, rule 6).
- The Bash deny rules in `.claude/settings.json` block any shell command whose text names the local env file or `data/`, including heredocs. Write such files with the editor tools.
- Points left open by the backend review are listed in D-017.
- `make e2e` is now the scratch run and cannot be pointed at the development stack (F-03). Before 2026-12-09 it signed in to whatever stack was running, and its specs deleted journal entries and check-in sources and overwrote the bad-day plan there; if it was ever run against the development stack, check Settings and the plan.
- Merge and split are not re-applied after a reprocess (D-070). A reprocess of a source whose concept was merged or split recreates the concept as the model proposes it.
