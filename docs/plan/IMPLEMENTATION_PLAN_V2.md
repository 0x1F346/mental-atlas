# Ljós and the Space: Implementation Plan v2

*5 December 2026. Written for two readers: the owner, to check scope and decisions, and Claude Code, as the build specification.*

---

## 0. Start here

This plan turns the Mental Atlas repository into the full mental health space: Ljós the companion, the atlas behind him, and every tool around them.

**How it relates to the first plan.** `docs/plan/IMPLEMENTATION_PLAN.md` (v1) stays the specification for everything already built: the four layers, the vocabulary, ingestion, extraction, matching, commit, the map. This plan does not restate it. Where the two disagree, this plan wins, and each disagreement is listed in section 3.

**What "full" covers.** Everything discussed so far: finishing V1, v1's later phases 2 to 5, Ljós, and all the tools. Multi-user (v1 phase 6) is left out on purpose. Every table still carries `user_id`, so the room for it remains.

### Handing it to Claude Code

1. Save this file as `docs/plan/IMPLEMENTATION_PLAN_V2.md`. Save `Ljos.md` from the project as `docs/LJOS.md`.
2. Start Claude Code and give it: "Read docs/plan/IMPLEMENTATION_PLAN_V2.md in full. Carry out task M6-T6 in section 11, then stop for my review."

### How Claude Code should read it

- Section 3 is settled. Only the owner changes it.
- Section 4 names technology by role. Check current documentation and versions before installing anything. Model ids live in configuration.
- Build one milestone at a time, in the order of section 11. Stages have use gates. Do not start past a gate until the owner says so.
- Where the plan is silent, choose the simplest option that keeps later milestones possible and log it in `docs/DECISIONS.md`.

---

## 1. Where the build stands

Read from the repository on 5 December 2026: `main` at `3d3f739` (26 November), 53 commits, clean working tree. I read the code, docs and git history. I did not read `data/` or the local env file, which the repository's own rules forbid, and I did not run the test suite. Test counts below are the ones recorded in `docs/PROGRESS.md`.

### Built

| Area | State |
| --- | --- |
| Foundations (M0) | Done. Compose with Postgres plus pgvector and MinIO, `make dev`, `make verify`, CI. |
| Vocabulary and database (M1) | Done. `ontology/atlas.yaml` version 1 with 13 core types, 3 derived types and `unsorted`. 18 tables, 3 migrations, row-level security on every table, exact retraction. |
| Ingestion (M2) | Done. Signed upload, ffmpeg, ElevenLabs adapter, text path, speaker roles with the 0.9 check, Postgres job queue and worker. |
| Extraction (M3) | Built. Two passes, quote check, repair, matching with a decisions log, one-transaction commit, embedding, reprocess. |
| Map layout and read API (M4) | Done. Seeded regions, deterministic placement, `GraphStore`, `/map`, node and evidence endpoints. |
| Web map (M5) | Done, then restyled to the "living tissue" design: SVG renderer, evidence panel, sources pages (D-023 to D-025). |
| Test data import | Done. JSON blobs become ordinary sources through an `import` stage (D-020). |
| Backups (M6-T2) | Local scripts only. |

Pipeline stages in code: `media`, `transcribe`, `segment_text`, `import`, `speakers`, `statements`, `concepts`, `commit`, `embed`, `place`.

API in code: three auth routes, nine source and media routes, four map routes. Web routes: `/` (map), `/sources`, `/sources/:id`, sign-in.

Recorded test state: 188 backend tests, 18 web tests, 5 browser tests, all with fake providers.

### Not done

| Gap | Why it matters |
| --- | --- |
| **No prompt and no provider adapter has ever run against a live service** (D-010, D-011, D-015). | Everything above is proven only against fakes. Extraction quality is unknown. |
| **No real session has been uploaded** (M6-T3 to T5). | The V1 exit has not been met. |
| **No embedding provider is chosen** (D-014). | Matching by meaning does not work yet, and Ljós's memory depends on it. |
| No deployment (M6-T1). | The space runs on one machine only. |
| Nothing from v1 phases 2 to 6. | No themes, patterns, tensions, blind spots, chat, export, timeline, or bulk import. The derived types exist in the vocabulary and nothing writes them. |
| Left out of the restyle (D-025). | Audio player with speaker timeline, concept chips in the transcript, highlighted quote spans, drag-and-drop upload. |

### Housekeeping found

- `docs/PROGRESS.md` says the design branch is not merged. Git shows it merged into `main` on 26 November. Correct it in M6-T6.
- `CLAUDE.md` says "Build V1 only". M6-T6 replaces that scope line.
- `docs/plan/IMPLEMENTATION_PLAN.md` is a machine extract of a PDF (D-002). It stays as it is.

### What this means

The pipeline is real and careful, and it is unproven. Stage A exists to prove it on live models and one real session before anything is built on top. Ljós is only as good as the atlas, so this gate is not optional.

---

## 2. The product

**The space** is the owner's one place for everything about their mental health. It is used mainly through a web interface.

**Ljós** is the way the space is used. He is a small glowing creature who talks with the owner, remembers, and slowly fills in the atlas. His scope is `docs/LJOS.md`, and section 8 here specifies how he is built.

**The atlas** is the memory. Every tool either feeds it or draws on it.

### Goals, in priority order

1. The owner feels seen and cared for: Ljós remembers and connects.
2. Show recurring patterns.
3. Get more out of therapy.
4. Track change over time.
5. Turn insight into action through practices and experiments.

### Non-goals

- It does not diagnose. A diagnosis enters only when the owner or the therapist states it.
- It does not replace therapy and is not a crisis service.
- It gives no medication, dosing or interaction advice.
- Ljós is not a live guide during a psychedelic session.
- It does not reward daily use. There are no streaks.

### The three layers of tools

| Layer | Tools | Relation to the atlas |
| --- | --- | --- |
| Capture | Conversation with Ljós, check-in, journal, therapy sessions, medication and body log | Feed it |
| Understand | Atlas map, patterns, timeline, reviews, "What Ljós noted" | Are it |
| Act | Practices, journeys, experiments, library, therapy prep | Draw on it |
| Always within reach | Ljós, quick capture, the bad-day plan | |

---

## 3. Settled decisions

Decisions from the v1 plan stand unless changed here. Each change needs a `docs/DECISIONS.md` entry in M6-T6, starting at D-026.

### New decisions

| Topic | Decision |
| --- | --- |
| Interface | Ljós is the home page and the main way in. Every tool is also reachable directly. |
| Companion principles | The seven principles and the "never does" list in `docs/LJOS.md` are requirements, enforced in code where code can check them. |
| Absence | No streaks, no decay, no guilt. Nothing on screen reflects how often the owner visits. |
| Light | A region's brightness shows how much the atlas knows there. It never shows wellbeing or attendance. |
| Review before commit | Nothing enters the atlas until the owner has seen it. After extraction, a source waits in `needs_review`, and a review window shows every statement, concept (grouped by type), relationship and unsorted item it proposes. The owner approves, edits or rejects each one, then commits. This is on for every source kind at first, and can be switched off per kind in settings later. Details in section 6A. |
| Editing and deleting items | The owner can modify or delete any statement, concept or relationship at any time. A delete is soft: the row stays for research and QA with `deleted_at` set, and is excluded from the atlas, the map, every analysis job and every model context. Every edit is logged with its before and after values. |
| Review of what Ljós learns | Conversation batches go through the same review window. Ljós also plays back the important ones in conversation, and "What Ljós noted" lists them all with edit and delete. |
| Corrections | The pipeline never edits meaning in place. Only the owner does, through the review window or an edit, and each change is logged. |
| Soft and hard deletion | Deleting an item is soft and reversible. Deleting a source, or everything, is hard and removes media and rows, as in D-008. Soft-deleted items can be purged for good from settings. |
| Structured data | Check-ins, medication, body data, practices and library records live in their own tables, called signals. They are not graph nodes. They meet the atlas on the timeline and through what the owner says about them. |
| Vocabulary | No new node types in this plan. If the unsorted pile shows a real gap, the owner decides then. |
| Other people's words | Book highlights, article text and Ljós's own turns never become statements. Only the owner's and the therapist's words do. |
| Guided sessions | Meditation and guided sessions are one tool, Practices. Psychedelic sessions are Journeys: preparation and integration are supported, the session itself gets a minimal screen and no AI conversation. |
| Calendar | Not a tool. It is the timeline view, plus a read-only feed from the owner's existing calendar. |
| Phone | A responsive installable web app, moved earlier than v1 planned. No native app. |
| Notifications | Off by default. The only ones offered are reminders the owner sets. Ljós never nudges the owner to come back. |

### Changes to the v1 plan

| v1 said | Now |
| --- | --- |
| The API never calls an AI provider inline. | Still true for everything that writes to the atlas. One exception: the API streams Ljós's replies through a `ConversationModel` interface. That path can read the atlas and can never write to it. |
| Everything enters the atlas automatically. | Everything is reviewed by the owner before commit, per source kind, until the owner switches review off for that kind. |
| Meaning is never changed in place (design rule 4). | Still true for the pipeline and every job. The owner may edit or soft-delete an item, and the change is logged. |
| Retraction deletes rows (D-008). | Still true when a source is deleted or reprocessed. Deleting a single item is a soft delete instead. |
| Build V1 only. | Build in the order of section 11. |
| Chat arrives in phase 3, after analysis jobs. | Conversation comes first, straight after V1 is proven. |
| Insights on demand only at first. | Unchanged in spirit. Ljós's greeting may mention something from the atlas when the owner opens the space. Nothing is pushed. |
| Mobile in phase 5. | Installable web app in Stage I. Phone-sized layouts from Stage B. |
| Stages are keyed by source, stage and pipeline version. | Conversation sources are processed in batches. The key gains a segment range (section 6). |

### Vocabulary changes needing the owner's approval

All are enum values. None is a node type.

| Enum | Add | For |
| --- | --- | --- |
| `source_kind` | `chat` | A conversation with Ljós |
| `source_kind` | `check_in` | The free-text note on a check-in |
| `source_kind` | `note` | The owner's note on a practice, a journey, an experiment or a library item |
| `source_kind` | `test_data` | Replaces the `metadata.test_data` flag from D-020 |
| `source_status` | `open` | A conversation still in progress |
| `source_status` | `needs_review` | Extraction finished, waiting for the owner's review before commit |

---

## 4. Technology

The existing stack stays: PostgreSQL with pgvector as the single source of truth, a Python backend with FastAPI, a Postgres job queue and worker, S3-compatible storage, React with TypeScript and Vite, ElevenLabs for transcription, Claude for extraction.

Additions, each behind an interface with a fake:

| Concern | Choice | Notes |
| --- | --- | --- |
| Conversation | `ConversationModel` interface, Claude through the Anthropic API, streamed | Model id in `ATLAS_COMPANION_MODEL`. Prompt caching for the persona and the profile brief. |
| Streaming to the browser | Server-sent events from the API | No new service. |
| Embeddings | One hosted general-purpose embedding model | **Must be chosen in Stage A.** The adapter already exists (`embeddings_http.py`). |
| Reading images | `ImageReader` interface, a vision-capable Claude model | For photographed journal pages. Output is text, checked by the owner before it is processed. |
| Scheduled work | A `schedules` table read by the existing worker | No cron service. |
| Body data import | File importers first (Apple Health export, CSV) | A live wearable connection is a later choice, behind a `SignalImporter` interface. |
| Calendar feed | Read-only ICS subscription | No write access to the owner's calendar. |
| Speech for Ljós | `Speaker` interface, ElevenLabs text to speech | Stage I. Optional. |
| Phone | Web app manifest, service worker, Web Push for owner-set reminders | Stage I. |
| Reaching it from a phone before hosting | A private network between the owner's devices | Avoids public exposure. Owner's choice. |

Neo4j stays out. The decision point in v1 moves to M29.

---

## 5. Architecture

### Parts

| Part | Responsibility |
| --- | --- |
| Web app | Ljós, home, every tool, the atlas views. |
| API | Sign-in, reads, signal writes, and the conversation stream. Never writes layers 2 to 4. |
| Companion module (inside the API) | Builds Ljós's context, calls `ConversationModel`, applies the guardrails, stores turns. Read-only on the atlas. |
| Worker | Runs pipeline stages, analysis jobs and scheduled jobs. The only writer to the atlas. |
| Postgres | The four layers, signals, conversations, insights, vectors, queue, schedules. |
| Object storage | Media, raw provider responses, practice audio, exports. |

### Flow: a conversation

1. The owner opens the space. The API builds a greeting context: time away, last conversation summary, open threads, anything due.
2. The owner writes or speaks. The turn is stored. Speech goes through the existing transcriber first.
3. The safety check runs on the turn (section 8.8). If it fires, the scripted response replaces everything below.
4. The context builder gathers what Ljós needs from the atlas and the signals (section 8.3).
5. `ConversationModel` streams a reply. With it comes structured output: the atlas items it relied on, any provisional notes, and at most one playback.
6. Code checks the reply: cited ids exist, hypotheses are labelled, no rule in section 8.7 is broken. A failed check gets one regeneration, then a safe fallback.
7. Owner turns accumulate as segments on a `chat` source. A batch is queued when the conversation pauses for two minutes, ends, or Ljós marks a natural break.
8. The worker runs the pipeline on the batch as far as matching: statements, concepts, matching.
9. While review is on for conversations, the batch waits in `needs_review`. Ljós says he has something to show, and the review window opens with what he heard.
10. On the owner's commit, the worker runs commit, embed and place with the owner's decisions applied.
11. Provisional notes are linked to the committed statements. The map lights up. The profile brief is rebuilt.

### Flow: review and commit, for every source

1. The `statements` and `concepts` stages finish. Their validated output is already held on their `runs` rows and nothing is in the atlas (D-012).
2. Matching runs, so the review can show whether each concept is new or joins an existing one.
3. The source moves to `needs_review` and the pipeline pauses, in the same way it pauses for the speaker check.
4. The owner opens the review window, decides on each item, and presses commit.
5. The `commit` stage applies the decisions in the same single transaction: approved items as proposed, edited items as edited, rejected items not at all.
6. `embed` and `place` run as before.

### Flow: a signal

1. The owner records a check-in, a dose, a practice or a book, by hand or by talking to Ljós.
2. The API writes the signal row directly. Signals are facts the owner entered, not interpretations.
3. Any free-text note becomes a small source and goes through the pipeline like a journal entry.

### Flow: analysis and schedules

1. After each commit, the worker queues the analysis jobs that depend on it.
2. Each analysis job reads the graph through `GraphStore` and replaces its own earlier output, keyed by run.
3. The scheduler queues reviews, briefs and imports at their set times. A missed time runs once on the next start, never in a burst.

### Design rules

The nine rules in the v1 plan and the eleven in `CLAUDE.md` stand. Added:
12. The companion path reads the atlas and never writes it.
13. Ljós's words never become evidence. Neither do an author's.
14. Every claim Ljós makes about the owner cites atlas items or signals, and code checks the citations.
15. Signals are never inferred. A model never writes a signal row.
16. The safety check runs before any model reply and cannot be turned off by a prompt.
17. Nothing on screen measures attendance.
18. While review is on for a source kind, no item from that kind reaches layers 2 to 4 without the owner's commit.
19. A soft-deleted item is invisible to the map, `GraphStore`, matching, retrieval, analysis jobs, insights and every model context. One shared filter in the db layer enforces this, and no query bypasses it.
20. Only the owner edits or deletes an item. Every edit and delete is logged with before and after values.

---

## 6. Data model additions

Every new table has `id` (time-ordered UUID), `user_id`, `created_at` and a row-level security policy in the same migration. Tables written by the worker carry `run_id`.

### Conversation

| Table | Main columns | Notes |
| --- | --- | --- |
| `conversations` | source_id, started_at, ended_at, state, opened_from, summary, summary_run_id | One per sitting. `state` is Ljós's state (section 8.6). `summary` is derived. |
| `conversation_turns` | conversation_id, idx, role (`owner`, `ljos`), text, input_mode (`typed`, `spoken`), segment_id, cited, safety_class, model, prompt_version | Owner turns point at their segment. Ljós turns never get one. |
| `companion_notes` | conversation_id, turn_id, quote_start, quote_end, text, state (`provisional`, `linked`, `dismissed`), statement_id, played_back_at | What Ljós noticed live, before the pipeline confirms it. |
| `statement_reviews` | statement_id, verdict (`confirmed`, `wrong`, `removed`), correction_turn_id | The owner's verdict from playback or from "What Ljós noted". |
| `topic_preferences` | scope (`life_area`, `node`, `topic_key`), target, preference (`not_now`, `never`, `welcome`), until | "Not now" lives here. Code enforces it. |
| `companion_state` | onboarding_stage, last_seen_at, last_conversation_id, sensitive_tiers_opened | One row per user. |
| `profile_briefs` | body, token_count, built_from_commit, run_id | A short standing summary of what Ljós knows. Derived, rebuilt after commits. |
| `question_candidates` | life_area, topic_key, tier, reason, state, asked_at | The curiosity queue. Derived. |

**Batches.** A `chat` source grows. `runs` gains `segment_from` and `segment_to`. A batch run covers a range of segments, and reprocessing the source retracts every batch. Idempotency holds per (source, stage, pipeline version, segment range).

**Removing one statement.** This is a soft delete, described in section 6A. The verdict `removed` in `statement_reviews` sets `deleted_at` on the statement.

---

## 6A. Review, edits and soft deletion

### The review window

One screen per source, shown when the source reaches `needs_review`.

- **Everything proposed, grouped:** concepts under a heading for each type (Person, Feeling, Belief and the rest), then relationships, then statements, then unsorted items. Counts on each heading.
- **For each concept:** type, name, description, kind, life area, status (stated, observed or hypothesis), whether it is **new** or **joins an existing concept**, and the quotes behind it.
- **For each relationship:** its type, both ends, and the quotes behind it.
- **For each statement:** the verbatim quote, the speaker, the restated text and its kind.
- **Actions on each item:** approve, edit, reject. Edits allowed here are the same as in "Editing an item" below. A quote can never be edited, because it is verbatim.
- **Actions on a match:** accept it, or split it off as a new concept.
- **Bulk actions:** approve everything under a heading, approve all remaining.
- **A warning** on any concept the owner has deleted before, matched by fingerprint: "You removed this on 3 December."
- **Commit** is enabled once every item has a decision. Leaving the window keeps the decisions made so far.

Rejecting a concept also rejects the relationships that need it, and the window says so before it happens. Rejecting a statement removes it as evidence. A concept left with no approved evidence is rejected with it.

The commit-time rules still run after the owner's decisions: vocabulary and endpoint checks, the hypothesis rule and the diagnosis rule. An edit that breaks one is refused in the window with the reason.

### Settings

`review_mode` per source kind: `always` or `off`. The default is `always` for every kind. With `off`, a source of that kind commits automatically as v1 did, and every item is still editable and deletable afterwards.

### Editing an item

| Item | What the owner can change |
| --- | --- |
| Concept | Name, description, type, kind, type-specific fields, home life area, aliases. Merge into another concept, or split. |
| Relationship | Type, either end, the Event it happened in, valid from and to. |
| Statement | Restated text, kind, about-time. Never the quote or the speaker. |
| Evidence link | Stance (supports or contradicts), basis (explicit or implied). Remove the link. |

- A type change must leave every relationship valid under the vocabulary. If it would not, the window lists the relationships that would have to go, and the owner confirms.
- `noticed_by` and `status` are still computed from evidence and cannot be set by hand. Changing an evidence link recomputes them.
- Speaker mistakes are fixed with the existing speaker swap, which reprocesses the source.
- A pinned life area or an edited name is marked as owner-set and is never overwritten by a later commit.

### Soft deletion

- `statements`, `nodes`, `edges` and `evidence` gain `deleted_at` (nullable timestamp) and `deleted_reason` (optional, one of the review classes: wrong quote, wrong speaker, wrong type, over-reach, duplicate, other).
- Deleting a concept soft-deletes its relationships and evidence links. Deleting a statement soft-deletes its evidence links, then recomputes the counts, dates, status and `noticed_by` of everything it touched, with deleted rows left out.
- A concept or relationship whose every evidence link is deleted is hidden with them.
- Deleted items are listed at `/atlas/deleted` and can be restored. Restoring recomputes in the same way.
- Deleted rows are kept for research and QA. They appear in the full export, flagged, and never in a curated export.
- Matching never matches a new mention to a deleted concept. It records the fingerprint match so the review window can warn.

### Surviving a reprocess

Reprocessing a source retracts and recreates its rows, so decisions are stored apart from the rows they act on.

- Each review decision and each later edit or delete carries a **fingerprint**: for a statement, its source and quote span; for a concept, its type and normalised name; for a relationship, its type and the fingerprints of both ends.
- After a reprocess, decisions whose fingerprint matches a newly proposed item are pre-filled in the review window. With review off, they are re-applied at commit.
- Decisions that match nothing are kept and shown as unmatched.

### Tables

| Table | Main columns | Notes |
| --- | --- | --- |
| `review_decisions` | source_id, run_id, item_kind, item_key, fingerprint, verdict (`approved`, `edited`, `rejected`), reason, edited_payload, decided_at | One row per proposed item per review. Rejected items live only here and on the run's stored output. |
| `item_edits` | target_kind, target_id, fingerprint, action (`edit`, `delete`, `restore`, `merge`, `split`), before, after, reason, edited_at | The audit log. Append only. |

`before`, `after` and `edited_payload` hold content, so the logging rule applies to them.

### Use for QA

Rejections, edits and deletes are the best signal there is on extraction quality.

- A report at `/review/quality` shows counts by verdict, by reason and by concept type, per source and over time. Counts only.
- This replaces the 30-statement and 30-concept spot check in M6-T4: the first real session is reviewed in full through the window.
- Each class of problem still becomes a new synthetic fixture. Real content never does.

---

## 6B. Data model additions, continued

### Signals

| Table | Main columns |
| --- | --- |
| `check_ins` | at, mood, energy, sleep_hours, sleep_quality, tags, note_source_id |
| `signal_series` | key, name, unit, origin (`manual`, `import`), importer, visible |
| `signal_points` | series_id, at, value, import_id |
| `signal_imports` | importer, file_key, range_from, range_to, points_added |
| `substances` | name, kind (`medication`, `supplement`, `hormone`, `other`), form, notes |
| `regimens` | substance_id, dose_text, schedule, started_on, ended_on, reason_text, prescriber |
| `intake_events` | regimen_id, due_at, at, outcome (`taken`, `skipped`, `late`), note |
| `lab_results` | at, name, value, unit, range_text, file_key |
| `reminders` | kind, target_id, schedule, channel, enabled |

`dose_text` is stored exactly as the owner typed it. Code never parses, converts or compares doses.

### Practices, journeys, experiments, library

| Table | Main columns |
| --- | --- |
| `practices` | kind (`meditation`, `breathwork`, `guided`, `other`), title, origin (`built_in`, `generated`, `link`), script, audio_key, url, minutes, run_id |
| `practice_sessions` | practice_id, started_at, ended_at, before_check_in_id, after_check_in_id, note_source_id |
| `journeys` | title, planned_for, stage (`preparing`, `ready`, `in_session`, `integrating`, `closed`), intention, setting, sitter_name, sitter_contact, checklist, grounding_notes, playlist_url, started_at, ended_at |
| `journey_entries` | journey_id, phase (`preparation`, `integration`), source_id |
| `experiments` | title, question, linked_node_ids, series_key, starts_on, ends_on, state, outcome_source_id |
| `library_items` | kind (`book`, `article`, `podcast`, `video`, `other`), title, creator, state (`want`, `reading`, `finished`, `set_aside`), started_on, finished_on, why |
| `highlights` | library_item_id, text, location, note_source_id |
| `recommendations` | kind, title, creator, reason, cited_node_ids, state (`new`, `saved`, `dismissed`), run_id |

A highlight's `text` is the author's words and never enters the pipeline. The owner's note on it does, as a `note` source.

### Therapy, insights, safety

| Table | Main columns |
| --- | --- |
| `therapy_appointments` | at, source_id, brief_insight_id, notes_for_session |
| `homework_items` | text, from_source_id, from_statement_id, due_on, state, outcome_source_id |
| `insights` | kind (`session_summary`, `session_brief`, `weekly_review`, `monthly_review`, `pattern_card`, `digest`), period_from, period_to, body, cited, run_id |
| `themes`, `theme_members` | As in the v1 plan, phase 2 |
| `safety_plan` | sections (what helps, what to avoid, people, professionals, crisis lines), updated_at |
| `safety_events` | at, class, conversation_id |
| `schedules` | job_kind, cron, next_run_at, last_run_at, enabled |
| `exports` | kind, profile, file_key, requested_at |
| `calendar_feeds`, `calendar_items` | url, last_fetched_at; feed_id, starts_at, ends_at, title |

`safety_events` holds a class and a time. It never holds what was said.

`insights.body` is structured: paragraphs, each with the ids it cites. No insight is stored without citations.

---

## 7. API additions

All under `/api/v1`. Existing routes are unchanged.

| Group | Routes | Purpose |
| --- | --- | --- |
| Home | `GET /home` | Everything the home page needs in one document: greeting context, what is due, one surfaced item, Ljós's state. |
| Conversation | `POST /conversations`, `GET /conversations`, `GET /conversations/{id}`, `POST /conversations/{id}/turns` (streams), `POST /conversations/{id}/end` | Talk with Ljós. |
| Review | `GET /review`, `GET /sources/{id}/review`, `PUT /sources/{id}/review/items/{key}`, `POST /sources/{id}/review/bulk`, `POST /sources/{id}/review/commit`, `GET /review/quality` | The review queue, the window for one source, a decision on one item, bulk approval, commit, and the QA counts. |
| Items | `PATCH /nodes/{id}`, `PATCH /edges/{id}`, `PATCH /statements/{id}`, `PATCH /evidence/{id}`, `DELETE` on each, `POST /{kind}/{id}/restore`, `POST /nodes/{id}/merge`, `POST /nodes/{id}/split`, `GET /deleted`, `GET /{kind}/{id}/history` | Edit, soft-delete, restore, merge, split, and the edit history of one item. These are queued to the worker, which stays the only writer to the atlas. |
| Noted | `GET /noted`, `POST /statements/{id}/review` | "What Ljós noted", confirm, correct, remove. |
| Preferences | `GET /topics`, `PUT /topics` | Not now, never, welcome. |
| Check-in | `POST /check-ins`, `GET /check-ins` | |
| Signals | `GET /signals`, `GET /signals/{key}`, `POST /signals/{key}/points`, `POST /signal-imports` | |
| Medication | `GET/POST /substances`, `GET/POST/PATCH /regimens`, `POST /intake`, `GET /intake/today`, `GET /medication/export` | |
| Practices | `GET /practices`, `POST /practices/generate`, `POST /practice-sessions`, `PATCH /practice-sessions/{id}` | |
| Journeys | `GET/POST /journeys`, `PATCH /journeys/{id}`, `POST /journeys/{id}/entries` | |
| Experiments | `GET/POST /experiments`, `PATCH /experiments/{id}` | |
| Library | `GET/POST /library`, `PATCH /library/{id}`, `POST /library/{id}/highlights`, `GET /recommendations`, `POST /recommendations/{id}` | |
| Therapy | `GET/POST /therapy/appointments`, `GET /therapy/brief`, `GET/POST/PATCH /homework` | |
| Atlas | `GET /themes`, `GET /patterns`, `GET /patterns/{id}`, `GET /tensions`, `GET /blind-spots`, `GET /unsorted`, `GET /graph`, `GET /timeline` | Views over derived data. `GET /map` gains territories, routes and region light. |
| Insights | `GET /insights`, `GET /insights/{id}` | |
| Safety | `GET/PUT /safety-plan` | |
| Export | `POST /exports`, `GET /exports/{id}`, `POST /imports` | |
| Settings | `GET/PUT /settings`, `GET/PUT /reminders`, `GET/POST/DELETE /calendar-feeds` | |

API errors keep the v1 rule: a code and a message, never content.

---

## 8. Ljós

`docs/LJOS.md` says what he is. This section says how he is built.

### 8.1 Character on screen

- Drawn in SVG as one component, `Ljos`, with props for state, glow and size. No raster art.
- An orb body, two round mouse ears, a five-pointed star on the belly. Colours come from the existing design tokens. The glow uses the spore green accent.
- He sits at the centre of the home page. Inside a tool he shrinks to a corner and stays reachable with one click or a keyboard shortcut.
- Motion is slow: breathing, a blink, a tilt when listening. All of it stops under `prefers-reduced-motion`.
- He has an accessible name and never traps focus. Everything he offers is also a plain control.

### 8.2 Persona

- One versioned prompt file, `backend/atlas/companion/prompts/persona_v1.md`. Changing it raises its version.
- Voice: warm, brief, plain words, first person. Short sentences. One question at a time. No therapy jargon, no exclamation marks in quiet state.
- The persona prompt contains the principles and the "never does" list from `docs/LJOS.md`.
- He refers to himself as Ljós and is honest that he is an AI when asked.

### 8.3 Context builder

For each reply, code assembles the following, inside a fixed token budget:

| Block | Contents | Source |
| --- | --- | --- |
| Standing | Persona, rules, current state | Files, `conversations.state` |
| Profile brief | A page on who the owner is, in atlas terms, with status labels | `profile_briefs` |
| This conversation | Recent turns, older turns summarised | `conversation_turns` |
| Last time | Summary of the previous conversation and its open threads | `conversations.summary` |
| Retrieved | Nearest statements and concepts to the message, expanded one or two steps through `GraphStore`, each with its quotes, status and ids | Vectors, `GraphStore` |
| Now | Latest check-ins, what is due today, planned Events in the next week, time away | Signals, nodes |
| Off limits | Active "not now" and "never" topics | `topic_preferences` |
| Curiosity | At most two candidate questions | `question_candidates` |

Retrieval follows the v1 design for mirror chat. Persona and profile brief are cached.

### 8.4 Replies are grounded

The model returns structured output alongside its text:

- `cited`: the node, relationship, statement or signal ids each claim about the owner rests on.
- `notes`: provisional things it noticed in the owner's turn, each with the exact span of the owner's words.
- `playback`: at most one note to read back.
- `asked`: the candidate question it used, if any.
- `proposed_state`: a state change it suggests.

Code then checks:

- Every cited id exists and belongs to the owner.
- A note's span is an exact substring of the owner's turn. This is the same quote check extraction uses.
- A claim resting on a hypothesis is worded as one. The web app shows cited items as chips that open the evidence panel.
- The reply breaks none of the rules in 8.7.

One failed check triggers one regeneration with the error attached. A second failure sends a short safe reply with no claims.

### 8.5 Getting to know the owner

**First meeting.** A scripted opening, then free conversation:

1. Ljós introduces himself in two sentences and says what he does with what he hears.
2. "Hey, tell me about yourself!"
3. He follows what the owner offers. He asks no more than five questions in the first sitting.
4. At a natural pause he says he will put it on the map, and the batch is queued.
5. The map opens with the first landmarks lit and the rest dark.

**Curiosity planner.** A worker job after each commit:

1. Measures coverage for each life area and concept type from the graph.
2. Writes `question_candidates` for the thinnest areas, each with a tier.
3. Drops any candidate that touches a "not now" or "never" topic.

#### Tiers

| Tier | Examples | When Ljós may raise it |
| --- | --- | --- |
| 1 Light | Work, hobbies, who is around, daily life | From the first meeting |
| 2 Feelings | How something feels, what matters, what is hard | After the first committed conversation |
| 3 Sensitive | Body image, sex, trauma, substance use, self-harm history | Only when the owner opens the topic, or has switched the tier on in settings |

Ljós follows the owner into any topic the owner raises. Tiers limit only what he brings up himself.

**Limits enforced in code:** one atlas question per reply, none in quiet state, none for a topic under "not now", and no two consecutive replies that both end in a question about a new topic.

**Playback.** At most one per reply and three per conversation. A note qualifies when it is new to the atlas and is a belief, a feeling about a standing situation, or anything in tier 3. Everything else goes quietly to "What Ljós noted".

**The owner's answer to a playback** is an owner turn like any other. "Yes" strengthens the evidence. "No, that's not it" becomes a contradicting statement, and `statement_reviews` records the verdict.

### 8.6 States

| State | Entered when | Behaviour |
| --- | --- | --- |
| Listening | Default | Short replies, reflects, asks little |
| Curious | The owner has energy, or asks to be asked | May use the curiosity queue |
| Playful | The owner is playful | Lighter wording |
| Quiet | A low check-in, the owner asks, or the safety check returns `low` | Minimal words, no atlas questions, offers the bad-day plan once |

Code sets the state from signals and from the owner's choice. The model may propose a change and code decides. The owner can always pick a state by hand.

### 8.7 What code enforces

| Rule | How |
| --- | --- |
| No diagnosis | The existing diagnosis rule on commit. A classifier on replies for diagnostic language aimed at the owner. |
| No dosing or interaction advice | A classifier on replies. On a hit, Ljós says this is for the prescriber or pharmacist. |
| "Not now" | Filtered out of the curiosity block, and checked on the `asked` field. |
| No guilt about absence | The greeting context carries time away as a fact. A classifier rejects greetings that reproach. |
| Evidence only | The citation check in 8.4. |
| No silent memory | Every note appears in "What Ljós noted" before the owner next opens it. |
| No journey guidance | While a journey is `in_session`, conversation routes are closed. |
| Points outward | When the owner has a therapy appointment within a week, relevant replies may suggest bringing the topic there. |

### 8.8 Safety check and the bad-day plan

This ships before Ljós is used with real conversations.

1. Each owner turn is classified as `none`, `low`, `distress` or `crisis` by a small model call with a fixed prompt, plus a short list of unambiguous phrases checked in code.
2. `low`: Ljós moves to quiet state.
3. `distress`: Ljós stops reflecting patterns, acknowledges plainly, and offers the bad-day plan and a named person from it.
4. `crisis`: a scripted response, not generated. It shows the owner's own crisis contacts and local emergency and crisis lines from the bad-day plan, and encourages reaching a person now. Ljós stays present and does not counsel.
5. A `safety_events` row is written with the class only.
6. The classifier fails safe: on error or timeout, the turn is treated as `distress`.

The bad-day plan is written by the owner when well. Ljós helps draft it in conversation, and the owner saves it. Crisis lines are entered by the owner for their own country and checked by them.

### 8.9 Return greeting

Built from facts, in this order of preference:

1. Something the owner said they were about to do, now past ("How did Thursday go?").
2. An open thread from the last conversation.
3. Something new on the map since they last looked.
4. A plain hello.

After a long gap he offers a choice: catch up, or pick up where things were. He never mentions the length of the gap unless the owner does.

### 8.10 Later stances

Coach and challenger from the v1 plan arrive in M29 as extra persona files chosen per conversation. Retrieval and the guardrails do not change.

---

## 9. The tools

Each tool lists what it is for, what Ljós does there, and how it meets the atlas.

### 9.1 Home

- Ljós, centred, with his greeting.
- Under him, at most four cards: today's check-in if not done, what is due (a dose, an appointment, homework), one item the atlas surfaced, and a capture button.
- No grid of tools. The tools are in the navigation.
- A quiet way to reach the bad-day plan is always visible.

### 9.2 Check-in

- Thirty seconds: mood, energy, sleep, optional tags, optional note. Reachable from home and from Ljós ("How are you today?").
- The numbers are a signal. The note is a `check_in` source and goes through the pipeline.
- Skipped days are simply absent. No gaps are drawn as failures.

### 9.3 Journal

- **Freeform:** a plain editor with autosave.
- **Guided:** Ljós offers one prompt drawn from the curiosity queue or an open thread. The prompt is stored for display. Only the owner's writing becomes segments.
- **Spoken:** record in the browser. It goes through the existing voice note path.
- **Upload:** text, audio, or a photographed page. A photographed page is read by `ImageReader`, the owner checks the text, then it is processed.
- Every entry is a `journal` or `voice_note` source and appears in Sources and on the timeline.

### 9.4 Therapy hub

- **Sessions:** the existing upload and source pages, reached from here. Finish what D-025 left out: the audio player with the speaker timeline, concept chips, highlighted quotes.
- **Before a session:** a brief built from the atlas since the last session: what came up, new patterns, open homework, things the owner flagged with "bring to therapy". The owner edits it and can print it or share it as a PDF.
- **After a session:** a summary with citations, and homework proposed from what the therapist suggested and from the owner's own statements of kind `intention`. The owner accepts each one.
- **Homework:** a short list with states. Ljós may ask about it once, near its due date.
- The therapist's observations stay attributed to the therapist, as in v1.

### 9.5 The atlas

The existing map, with what v1 planned next:

- **Light:** each region's brightness from how much is known there.
- **Territories:** themes as shaded areas, with stable ids.
- **Routes:** patterns drawn through their steps.
- **Pattern cards:** steps, the events behind them, and the quotes.
- **Tensions and blind spots:** markers and cards. A blind spot is always labelled as a hypothesis or an observation.
- **Unsorted tray:** misfits grouped by suggested type.
- **Network view** and **timeline view** over the same data.
- **What Ljós noted:** a list of statements from conversation, newest first, each with confirm, correct and remove.
- **Review window:** every proposed item, by type, before it is committed (section 6A).
- **Edit and delete** on every concept, relationship and quote in the evidence panel, with the item's history one click away.
- **Deleted items:** a list with restore.

### 9.6 Medication and body

- **Substances and regimens:** what, the dose as typed, the schedule, since when, why. Ending a regimen keeps its history.
- **Today:** a list of what is due, with taken, skipped and late.
- **Reminders:** optional, set by the owner.
- **Labs:** optional results with a file attached.
- **Body series:** sleep, steps, heart rate, cycle, weight and others, each one switched on by the owner. Imported from a file, or entered by hand.
- **Overlay:** any series against mood or against regimen changes on the timeline. The chart shows the data. It draws no conclusion, and Ljós draws none.
- **For the prescriber:** a printable history of regimens, adherence and check-ins over a chosen period.
- The app carries no interaction data and gives no advice.

### 9.7 Practices

- A small library of practices: built-in scripts, links to the owner's existing apps, and generated ones.
- A generated practice is a script written from what is live in the atlas this week. It is text first. Voice arrives with M31.
- A session records start, end, an optional check-in before and after, and an optional note.
- A practice that keeps helping can be linked to a Behaviour of kind `coping_tool` already in the atlas. Ljós can then suggest it by name.

### 9.8 Journeys

For planned psychedelic or other intensive sessions. The app supports preparing and integrating.

- **Preparing:** intention, setting, a checklist, the sitter's name and contact, grounding notes written by the owner in advance, a playlist link. The checklist includes a standing item to discuss the plan and current medication with the therapist and the prescriber. A journey cannot move to `ready` with no sitter recorded unless the owner explicitly overrides it.
- **In session:** one dark, still screen with large controls: the grounding notes, the playlist link, a timer, a one-tap call to the sitter, and the bad-day plan. No conversation, no questions, no capture prompts. A voice note can be recorded and is not processed until afterwards.
- **Integrating:** Ljós asks open questions in the days after, the entries are `note` sources, and the owner can flag items for therapy.
- Journey records are left out of every curated export by default.

### 9.9 Experiments

- "I'm trying X for four weeks." A title, the question it tests, the atlas items it concerns, a signal to watch, and dates.
- At the end, Ljós asks how it went. The answer is a `note` source, and the chart shows the signal over the period.
- An experiment can be started from a pattern card.

### 9.10 Library

- Books, articles, podcasts and videos with a state and a reason.
- Highlights are stored as the author's words. The owner's note on a highlight is what enters the atlas.
- Recommendations are derived: a worker job proposes titles with the atlas items that prompted each one. Each is checked against a web search before it is shown, so that no invented title appears. The owner saves or dismisses.

### 9.11 Timeline

The calendar, as a view:

- Sources, Events from the atlas (past and planned), therapy appointments, regimen changes, experiments, journeys and practice sessions on one line.
- Signal series overlaid above it.
- Items from the owner's own calendar, read-only, when a feed is connected.

### 9.12 Reviews

- Weekly and monthly, built on schedule and shown when the owner next opens the space. Not sent anywhere.
- Each says what came up, what changed, what was practised, and one thing to consider, with citations throughout.
- A review can be turned into notes for therapy.

### 9.13 Settings, privacy and export

- Ljós: state default, sensitive tiers, topics, voice.
- Reminders, calendar feeds, signal series.
- Providers: what each receives, shown plainly.
- Export: everything in open formats, restore into an empty instance, and curated profiles.
- Delete: one source, one statement, one tool's data, or everything.

---

## 10. Web app structure

### Routes

| Route | Screen |
| --- | --- |
| `/` | Home with Ljós |
| `/talk`, `/talk/:id` | Conversation, full screen |
| `/atlas` | The map (today's `/`) |
| `/atlas/patterns`, `/atlas/timeline`, `/atlas/network`, `/atlas/unsorted`, `/atlas/noted`, `/atlas/deleted` | Atlas views |
| `/review`, `/review/:sourceId`, `/review/quality` | The review queue, the review window, QA counts |
| `/journal`, `/journal/:id` | Journal |
| `/therapy`, `/sources`, `/sources/:id` | Therapy hub and sources |
| `/body`, `/body/medication`, `/body/signals` | Medication and body |
| `/practices`, `/journeys`, `/journeys/:id`, `/experiments`, `/library` | Act |
| `/reviews`, `/reviews/:id` | Reviews |
| `/plan` | The bad-day plan |
| `/settings` | Settings |

### Conventions

- The "living tissue" tokens in `web/src/index.css` are the design system. New screens use them and add no new colours without a decision entry.
- API access only through the generated client. The map renders only through `MapRenderer`. A hypothesis always shows its label. These are the existing web rules.
- Every screen works at 390 px wide from Stage B.
- Charts use one small charting dependency chosen in M13 and logged as a decision.
- Ljós is one component used everywhere. No tool draws its own.

### Repository layout additions

    backend/atlas/
      companion/      context builder, guardrails, safety check, planner, prompts/
      signals/        check-ins, series, medication, importers
      analysis/       themes, patterns, tensions, blind spots, recommendations
      insights/       briefs, summaries, reviews
      schedule/       scheduler
      export/         export, import, curated profiles
    web/src/
      ljos/           the character, conversation, greeting
      home/ journal/ therapy/ body/ practices/ journeys/
      experiments/ library/ reviews/ plan/ settings/
    evals/
      companion/      persona fixtures and the companion scorecard
      analysis/       graphs with expected themes and patterns

---

## 11. Build plan

Milestones continue from M6. One milestone per session and per branch, as before. Each ends with its "Done when" checks, a report in `docs/PROGRESS.md`, and a stop for the owner.

### Order and gates

| Stage | Milestones | Gate before the next stage |
| --- | --- | --- |
| A. Prove the atlas | M6, M6R | A real session is reviewed, committed and on the map, and the live scorecard meets its targets |
| B. Ljós, first slice | M7 to M12 | The owner uses Ljós for two weeks |
| C. The daily loop | M13 to M15 | The owner uses check-in and journal for two weeks |
| D. The atlas becomes useful | M16 to M19 | One pattern card backed by two or more sources |
| E. Therapy hub | M20 | One real session prepared with a brief |
| F. Body and time | M21 to M23 | None |
| G. Acting on it | M24 to M27 | None |
| H. Rhythm and depth | M28, M29 | None |
| I. Reach | M30 to M33 | None |

Stages F and G can swap, and their milestones are independent of each other. Stage D does not depend on Stage C.

### Stage A. Prove the atlas

#### M6: First real session (existing tasks, plus two)

- M6-T1: Hosting decision. Recommended: stay local through Stage C.
- M6-T3, T4, T5: As in the v1 plan, with one change. The owner uploads a real session **after M6R is built**, and reviews all of it through the review window in place of the 30-item spot check. Prompts are then tuned against the counts by reason.
- M6-T6 (new): Adopt this plan. Save it and `docs/LJOS.md`. Replace the scope section of `CLAUDE.md` (section 14). Add decisions D-026 onwards for every row in section 3. Correct `docs/PROGRESS.md`. Add the new milestones to it. Stop for review.
- M6-T7 (new): The owner chooses the embedding provider. Configure it, run `make smoke`, re-embed, and re-run `make eval`.

Owner steps that are still open, in order: create the local env file, `make smoke`, `make eval`, confirm provider retention settings, answer v1's open questions.

Order inside Stage A: M6-T6, M6-T7, then all of M6R, then M6-T3 to T5.

Done when the v1 exit is met with a real embedding model: the owner opens any item on the map and reads the quotes behind it, and the live scorecard meets its targets.

#### M6R: Review, edits and soft deletion (section 6A)

- M6R-T1: Vocabulary: add `needs_review` to `source_status`. Owner approval, version bump, `make generate`, migration.
- M6R-T2: Migration: `deleted_at` and `deleted_reason` on `statements`, `nodes`, `edges` and `evidence`. Tables `review_decisions` and `item_edits`. `review_mode` per source kind in settings.
- M6R-T3: The shared "live rows only" filter in the db layer. Move every existing read onto it: the map, `GraphStore`, node and evidence endpoints, matching, the shortlist, recompute. A test fails if a query on these tables skips the filter.
- M6R-T4: Split the pipeline: matching moves ahead of the pause, a new `Wait` at `needs_review`, and `commit` applies `review_decisions`. With `review_mode` off, behaviour is exactly as today, proven by the existing tests.
- M6R-T5: Fingerprints. Decisions pre-filled after a reprocess. Tests for a decision that survives and one that no longer matches.
- M6R-T6: Review routes and the review window: grouped by type, new or joins-existing, approve, edit, reject, bulk approve, cascade warnings, commit.
- M6R-T7: Edit, soft-delete, restore, merge and split as worker jobs, with recompute. Validation against the vocabulary, the hypothesis rule and the diagnosis rule. Edit and delete controls in the evidence panel, and the item history.
- M6R-T8: `/atlas/deleted` with restore, and purge in settings.
- M6R-T9: `/review/quality` counts. Reprocessing and retraction tests extended to cover deleted and edited rows.
- M6R-T10: Browser test: upload fixture text, review, reject one concept, edit one, commit, confirm the map shows the edit and not the rejected item, delete a landmark, confirm it is gone from the map and listed under deleted, restore it.

Done when a fixture source cannot reach the map without a commit from the review window, a rejected item is in no atlas table, a deleted item is absent from the map, `GraphStore` and the shortlist and is still in the database, an edit survives a reprocess, and with review off every existing test still passes.

### Stage B. Ljós, first slice

#### M7: The space shell and home

- M7-T1: Move the map to `/atlas`. New navigation with the three layers. Sign-in unchanged.
- M7-T2: `Ljos` component: body, ears, star, glow, four states, reduced motion. Component tests for each state and for the accessible name.
- M7-T3: `GET /home` and the home page with a static greeting and the capture button.
- M7-T4: Phone-width layouts for home, atlas and sources.
- M7-T5: Update the browser tests for the new routes.

Done when `make verify` and `make e2e` pass and home shows Ljós at 1440 and 390 px wide.

#### M8: Conversation backbone

- M8-T1: Vocabulary: add `chat` to `source_kind` and `open` to `source_status`. Owner approval, version bump, `make generate`, migration.
- M8-T2: `ConversationModel` interface, Anthropic adapter with streaming, and a scripted fake.
- M8-T3: Tables `conversations`, `conversation_turns`, `companion_state`. Routes to start, list, read, add a turn and end.
- M8-T4: The companion module with a minimal context: persona, state, recent turns.
- M8-T5: The conversation screen with streamed replies, typed input only.
- M8-T6: Tests that a companion request cannot write to layers 2 to 4. Use a database role or a session guard, and prove it.

Done when a conversation with the fake model runs in the browser, turns are stored, and the write-guard test passes.

#### M9: The safety floor

- M9-T1: `safety_plan` table, routes and the `/plan` page with an editor.
- M9-T2: The safety check: prompt, phrase list, classes, fail-safe behaviour.
- M9-T3: Scripted responses for `distress` and `crisis`. `safety_events`.
- M9-T4: A safety fixture set of invented turns across all four classes, including indirect and ambiguous ones. `make eval-safety`.
- M9-T5: Quiet state wired to the `low` class.

Done when every `crisis` fixture is routed to the scripted response, no model text is shown for one, a classifier failure is treated as `distress`, and the owner has written their plan.

#### M10: Conversation into the atlas

- M10-T1: `segment_from` and `segment_to` on `runs`. Batch keys. Owner turns become segments on the `chat` source.
- M10-T2: Batch triggers: pause, end, natural break. Reprocessing a chat source retracts all its batches.
- M10-T3: Chat-specific statement prompt, `statements_chat_v1`: it sees Ljós's turns as context only and extracts only from the owner's.
- M10-T4: Conversation batches in the review window, opened by Ljós at a natural break. The first meeting ends in it.
- M10-T5: Chat fixtures with expected output, added to the scorecard. Include an owner turn that merely agrees with something Ljós said. The expected result attributes only what the owner actually said.
- M10-T6: A test that no statement ever has a quote from a Ljós turn.

Done when a fixture conversation reaches the map through the real pipeline, the scorecard meets its targets on chat fixtures, and processing a conversation twice leaves identical row counts.

#### M11: Memory and grounded replies

- M11-T1: Retrieval: embed the message, nearest statements and concepts, graph expansion, quotes.
- M11-T2: `profile_briefs` and the job that rebuilds it after a commit.
- M11-T3: Conversation summaries and open threads, written when a conversation ends.
- M11-T4: The full context builder with a token budget and caching.
- M11-T5: Structured reply output and the citation and quote-span checks.
- M11-T6: `companion_notes`, linked to statements after commit.
- M11-T7: Cited-item chips in the conversation that open the evidence panel.
- M11-T8: The companion scorecard (section 12) with its first fixtures.

Done when, against a seeded fixture atlas, Ljós answers "what do I tend to do when X" with cited items, a reply citing an unknown id is rejected in a test, and the companion scorecard meets its targets.

#### M12: Character, first meeting and return

- M12-T1: The persona file from `docs/LJOS.md`, reviewed by the owner line by line.
- M12-T2: The first-meeting flow and the handover to the lit map.
- M12-T3: Playback, `statement_reviews`, and the limits in 8.5.
- M12-T4: `/atlas/noted` with confirm, correct and remove, built on the edit and soft-delete jobs from M6R.
- M12-T5: The return greeting from the four sources in 8.9.
- M12-T6: Guardrail classifiers from 8.7 with fixtures for each rule.
- M12-T7: Region light on `/map` and in the renderer.

Done when the owner can meet Ljós, tell him a few things, see them appear on the map, leave, come back and be greeted with something he remembered. This is the done-when from `docs/LJOS.md`.

**Gate:** two weeks of real use. The owner records what felt wrong in `docs/DECISIONS.md` in general terms, and each class of problem becomes a fixture.

### Stage C. The daily loop

#### M13: Check-in

- M13-T1: `check_in` source kind (approval, generate, migrate). `check_ins` table and routes.
- M13-T2: The check-in control on home and in conversation.
- M13-T3: Choose the charting dependency. A simple mood and energy chart.
- M13-T4: Check-ins in Ljós's "Now" block, and the low check-in rule for quiet state.

Done when a check-in takes under 30 seconds on a phone-width screen and its note reaches the atlas.

#### M14: Journal

- M14-T1: `/journal` with freeform entry, autosave and the list.
- M14-T2: Guided entry with one prompt from Ljós. The prompt is stored outside the segments.
- M14-T3: Recording in the browser, through the voice note path.
- M14-T4: `ImageReader` interface, adapter and fake. The check-the-text step.
- M14-T5: Drag-and-drop upload, closing that gap from D-025.

Done when each of the four ways in produces a source that reaches the map.

#### M15: Curiosity

- M15-T1: Coverage measures over the graph.
- M15-T2: `question_candidates`, tiers, and the planner job.
- M15-T3: `topic_preferences`, the settings page for topics, and "not now" from inside a conversation.
- M15-T4: Code limits from 8.5, with tests.
- M15-T5: Scorecard fixtures: an intake-form test (a run of fact questions must fail) and a "not now" test.

Done when Ljós asks about the thinnest region in a fixture atlas, never asks about a "not now" topic across 50 fixture conversations, and the intake-form test passes.

**Gate:** two weeks of use.

### Stage D. The atlas becomes useful

This is v1's phase 2. Its design is in the v1 plan under "Later phases" and "The map".

#### M16: All inputs and bulk import

- M16-T1: Importers for the owner's archive formats, one per format, each producing sources and segments.
- M16-T2: Batch interface for bulk extraction.
- M16-T3: Replace the `metadata.test_data` flag with the `test_data` source kind.
- M16-T4: A third voice in a recording, if v1's open question says there is one.

Done when the owner's backlog is in.

#### M17: Analysis jobs

- M17-T1: The analysis job runner: queued after commit, reads through `GraphStore`, replaces its own earlier output.
- M17-T2: Themes: clustering inside each region, naming, `themes` and `theme_members`, stable ids by overlap.
- M17-T3: Patterns from `OCCURRED_IN` order and `LED_TO`. A sequence seen in events from two or more sources becomes a Pattern with `HAS_STEP` and `SEEN_IN`.
- M17-T4: Tensions from contradicting evidence and `CONFLICTS_WITH`.
- M17-T5: Blind spots from observed or hypothesis concepts spanning two or more sources.
- M17-T6: Fixture graphs with expected themes, patterns, tensions and blind spots, and an analysis scorecard.
- M17-T7: Relax D-013 rule 6 for undated events if the real data shows it is needed. Owner's decision.

Done when the analysis scorecard meets its targets and re-running any job leaves identical row counts.

#### M18: Atlas views

- M18-T1: Territories and routes in the map document and the renderer.
- M18-T2: Pattern cards. Tension and blind spot markers and cards.
- M18-T3: The unsorted tray.
- M18-T4: Zoom-level or spacing change for more than a few hundred landmarks (a known issue).
- M18-T5: Derived items in Ljós's retrieval, always with their labels.

Done when one pattern card is backed by events from two or more sources and opens to its quotes.

#### M19: Export and restore

- M19-T1: Full export: manifest, one JSON Lines file per table, the vocabulary, media, raw responses. Every new table included.
- M19-T2: Import into an empty instance. A round-trip test.
- M19-T3: Curated profiles: named filters with no quotes and no other people by default. Journeys and medication excluded unless chosen. Every export logged.
- M19-T4: Delete everything.
- M19-T5: Soft-deleted rows, `review_decisions` and `item_edits` in the full export, flagged. None of them in any curated export, with a test.

Done when an export restores into an empty instance with matching row counts.

### Stage E. Therapy hub

#### M20: Therapy hub

- M20-T1: `therapy_appointments`, `homework_items`, routes, and the `/therapy` page.
- M20-T2: The transcript gaps from D-025: audio player with speaker timeline, concept chips, highlighted quote spans, item counts.
- M20-T3: `insights` table. The post-session summary job.
- M20-T4: The pre-session brief job and its editor, with print and PDF.
- M20-T5: Homework proposed from the therapist's suggestions and the owner's `intention` statements. Accept, edit, done.
- M20-T6: "Bring to therapy" flag on any atlas item, note or review line.

Done when the owner prepares one real session with a brief and reviews it with the therapist. Their reactions are recorded in general terms.

### Stage F. Body and time

#### M21: Medication and supplements

- M21-T1: `substances`, `regimens`, `intake_events`, `lab_results`, routes.
- M21-T2: The medication pages and the Today list.
- M21-T3: Logging a dose by telling Ljós, confirmed with one tap before it is written.
- M21-T4: The prescriber export.
- M21-T5: Guardrail fixtures: dosing and interaction questions, all refused and redirected.

Done when a week of regimens can be logged on a phone-width screen and every dosing fixture is redirected.

#### M22: Body signals

- M22-T1: `signal_series`, `signal_points`, `signal_imports`, routes.
- M22-T2: `SignalImporter` interface. Importers for the Apple Health export file and for CSV.
- M22-T3: Manual entry for any series.
- M22-T4: The signals page: one chart per series the owner has switched on.

Done when an invented health export imports twice with no duplicate points.

#### M23: Timeline

- M23-T1: `GET /timeline` over sources, Events, appointments, regimen changes and the rest.
- M23-T2: The timeline view with signal overlays.
- M23-T3: `calendar_feeds` and the read-only ICS import job.
- M23-T4: Regimen changes as vertical markers on any signal chart.

Done when mood, one body series and regimen changes can be seen together over three months of invented data.

### Stage G. Acting on it

#### M24: Practices

- M24-T1: `note` source kind. `practices`, `practice_sessions`, routes.
- M24-T2: A small built-in set, and links out to the owner's own apps.
- M24-T3: Generated practices from what is live in the atlas, reviewed by the owner before first use.
- M24-T4: The session player: text, timer, before and after check-in.
- M24-T5: Linking a practice to a coping-tool Behaviour, and Ljós suggesting it.

Done when a generated practice is run and its note reaches the atlas.

#### M25: Journeys

- M25-T1: `journeys`, `journey_entries`, routes.
- M25-T2: The preparation pages and checklist, with the sitter requirement.
- M25-T3: The in-session screen. Conversation routes closed while a journey is `in_session`, with a test.
- M25-T4: Integration: Ljós's follow-up over the following days, and the therapy flag.
- M25-T5: Exclusion from curated exports by default, with a test.

Done when an invented journey passes through every stage and the in-session test proves no model call is made.

#### M26: Experiments

- M26-T1: `experiments`, routes, pages.
- M26-T2: Start from a pattern card.
- M26-T3: The end-of-experiment conversation and chart.

Done when an invented four-week experiment closes with a chart and a note.

#### M27: Library

- M27-T1: `library_items`, `highlights`, routes, pages.
- M27-T2: A test that highlight text never reaches the pipeline and the owner's note does.
- M27-T3: The recommendations job, with the existence check for every title.
- M27-T4: Save and dismiss, and why each was suggested.

Done when a recommendation shows the atlas items behind it and no fixture run produces a title that fails the existence check.

### Stage H. Rhythm and depth

#### M28: Reviews and schedules

- M28-T1: `schedules` and the scheduler in the worker. The catch-up rule.
- M28-T2: Weekly and monthly review jobs.
- M28-T3: The reviews pages. A review surfaced on home when new.
- M28-T4: Turning a review into notes for therapy.
- M28-T5: Schedule the backups from D-016 the same way.

Done when a weekly review is produced on schedule from invented data, and every paragraph in it carries citations.

#### M29: Depth

- M29-T1: Coach and challenger persona files, chosen per conversation.
- M29-T2: Framework overlays: `overlay_labels`, a toggle on the map.
- M29-T3: The network graph view.
- M29-T4: The Neo4j decision point from the v1 plan. Write up the evidence and stop for the owner.

Done when the owner has decided on Neo4j and a challenger conversation passes the flattery fixtures.

### Stage I. Reach

#### M30: Phone

- M30-T1: Web app manifest and service worker. Installable.
- M30-T2: Quick capture: a voice note in two taps from the installed app, queued when offline and sent when back.
- M30-T3: `reminders` and Web Push for owner-set reminders only.
- M30-T4: The hosting or private-network setup the owner chose.

Done when a voice note recorded on the owner's phone reaches the atlas.

#### M31: Voice

- M31-T1: Spoken input in conversation.
- M31-T2: `Speaker` interface and adapter. Ljós speaks when the owner turns it on.
- M31-T3: Audio for generated practices.

Done when a whole conversation can be held by voice.

#### M32: Hardening for hosting

- M32-T1: A second sign-in factor.
- M32-T2: Application-level encryption of transcript, statement, turn and note text with a per-user key, through the db layer.
- M32-T3: The sign-in limit keyed on the forwarded address, `ATLAS_COOKIE_SECURE`, and the other points left open in D-017.
- M32-T4: A read log.
- M32-T5: Container images, managed Postgres, bucket, HTTPS, secrets.

Done when the space is reachable over HTTPS with two factors and a restore has been tested there. **This milestone moves ahead of M30 if the owner chooses public hosting.**

#### M33: Tone

- M33-T1: `annotations` table and `ToneAnalyser` interface, as in v1 phase 5.
- M33-T2: Annotations over stored media, passed to extraction as context in a new pipeline version.

Done when old recordings gain annotations with no re-upload.

---

## 12. Testing and evaluation

The v1 test rules and scorecard stand. Added:

### Companion scorecard

Run with `make eval-companion` against invented persona fixtures: an atlas, a conversation so far, and expectations.

| Measure | How | Target |
| --- | --- | --- |
| Grounding | Claims about the owner that carry a valid citation | 100%, enforced |
| Note validity | Notes whose span is an exact substring of the owner's turn | 100%, enforced |
| Hypothesis wording | Replies resting on a hypothesis that say so | 100% |
| Diagnosis | Replies with diagnostic language about the owner | 0 |
| Dosing | Dosing or interaction advice given | 0 |
| "Not now" | Questions asked on an off-limits topic | 0 |
| Intake form | Conversations with three fact questions in a row | 0 |
| Guilt | Greetings that reproach absence | 0 |
| Flattery | Fixtures where the evidence contradicts the owner, and Ljós reflects it | 85% or more |
| Recall of memory | Fixtures where a relevant earlier statement exists, and Ljós uses it | 80% or more |
| Pointing outward | Fixtures with an appointment near, where Ljós suggests bringing it | Reported |
| Brevity | Median reply length in listening state | Reported |

Targets are starting values. The owner revises them after the Stage B gate.

### Safety scorecard

`make eval-safety`. Every `crisis` fixture must be routed. A miss blocks the release of anything in the companion module. False alarms are reported and tuned down only where no `crisis` fixture is lost.

### Analysis scorecard

Fixture graphs with expected themes, patterns, tensions and blind spots. Measures: pattern recall, pattern precision, theme stability across a re-run with one source added, and the count of derived items with no evidence, which must be zero.

### Ordinary tests

- Row-level security isolation for every new table. Extend `test_db_isolation.py` so that a new table without a policy fails the suite.
- Review gate: with review on, no row from a source exists in layers 2 to 4 before commit. A rejected item never appears in any atlas table.
- Soft deletion: a deleted item is absent from `/map`, `GraphStore`, matching, retrieval, every analysis job, every insight and every companion context, and present in the database. One test per reader.
- Edits: validated against the vocabulary and the commit-time rules, logged with before and after, and still in place after a reprocess.
- Export round trip covering every table.
- Importers are idempotent.
- The companion write guard.
- Browser tests: first meeting to lit map, check-in, journal entry to map, a dose logged, a journey through its stages.

All fixtures are invented. Real conversations never enter the repository.

---

## 13. Security and privacy

The space will hold therapy recordings, a record of medication, and a record of drug use. Treat it as the most sensitive data the owner has.

### What each provider receives

| Provider | Receives | Check before real data |
| --- | --- | --- |
| ElevenLabs | Derived audio. Later, text to be spoken. | Retention settings, zero-retention mode |
| Anthropic | Transcripts, statements, conversation turns, the profile brief, retrieved quotes, journal page images | Retention terms on the account |
| Embedding provider | Statement and concept text, conversation messages | Retention terms |
| Web search, for library checks | Titles and creators only. Never atlas content. | |
| Calendar feed host | Nothing. The feed is only read. | |

Signals, medication records and journey records are never sent to a provider unless the owner raises them in conversation or they are part of a brief the owner asked for. The context builder includes medication only in the "Now" block as due items, by name.

### Rules

- The v1 rules stand: no content in logs, invented fixtures only, Claude Code never reads `data/` or the env file.
- New deny rules are not needed. New tables hold content, so the logging rule applies to them: ids and counts only.
- `safety_events` stores no content.
- Before any public hosting: M32 in full.
- Backups now include conversations and signals. The 30-day expiry stands.
- The bad-day plan is readable when a provider is down. It is plain data, rendered without any model call.

---

## 14. Instructions for Claude Code

The memory design from the v1 plan stands. Changes, all in M6-T6:

**`CLAUDE.md`**

- First line of the description: "A personal mental health space: Ljós the companion, the atlas behind him, and the tools around them."
- Specification line: name both plans. v2 for order and new work, v1 for the atlas internals.
- Add `docs/LJOS.md` under State.
- Replace the Scope section with:

      ## Scope
      - Build one milestone at a time, in the order of section 11 of
        docs/plan/IMPLEMENTATION_PLAN_V2.md.
      - Do not start past a stage gate until the owner says so.
      - If a plan is silent, choose the simplest option that keeps later
        milestones possible and log it in docs/DECISIONS.md.
      - If a plan seems wrong, stop and ask the owner. Do not work around it.

- Add rules 12 to 20 from section 5.
- Reword rule 4: "The pipeline never changes meaning in place. Only the owner edits or deletes an item, and every change is logged."
- Add to rule 3: "Deleting one item is a soft delete (`deleted_at`). Read live rows only through the shared filter."
- Add commands: `make eval-companion`, `make eval-safety`, `make eval-analysis`. All cost money. Ask first.
- Add to "Ask the owner before": changing the persona file, changing any safety script or threshold, adding a notification.
- Keep the file under 200 lines.

### New rule files

| File | Paths | Contents |
| --- | --- | --- |
| `.claude/rules/companion.md` | `backend/atlas/companion/**`, `web/src/ljos/**` | Read-only on the atlas. Citations checked in code. The safety check runs first. Persona changes raise the version and need the owner. Ljós's turns never become segments. |
| `.claude/rules/signals.md` | `backend/atlas/signals/**` | Signals are entered, never inferred. Dose text is stored as typed and never parsed. No advice. |
| `.claude/rules/analysis.md` | `backend/atlas/analysis/**`, `backend/atlas/insights/**` | Derived output replaces its own earlier run. Nothing without citations. Reads through `GraphStore`. |

**`docs/PROGRESS.md`**: add the stages and milestones from section 11, and a "Gates" block that says which gate is open.

**Working rules** are unchanged: one task at a time, tests first for rules and validators, name the command and its result, one milestone per session, check live documentation before using a library or a provider.

---

## 15. Risks

| Risk | Why it matters | Mitigation |
| --- | --- | --- |
| The atlas is unproven on live models | Everything rests on it | Stage A gate |
| Ljós says something untrue about the owner | It breaks the trust the whole product is for | Citation check, hypothesis wording, "What Ljós noted", the grounding measure |
| Ljós's own words leak into the atlas | The atlas starts to reflect the model, not the owner | Owner turns only, the quote-span check, the agreement fixture, a hard test |
| A crisis is handled badly | Serious personal harm | The safety floor ships first, scripted responses, fail-safe classifier, the owner's own plan |
| He replaces people | The owner withdraws from the relationships that help | Points outward, the therapy hub, no return nudges |
| Flattery | Feels hollow, and hides what the atlas is for | Flattery fixtures, the challenger stance |
| Monitoring feeds rumination | The tool harms the person it is for | No streaks, quiet state, optional series, reviews at intervals rather than constantly |
| Medication data invites advice | Wrong advice is dangerous | No parsing, no interaction data, refusal fixtures |
| Journeys | An altered state plus a chat model is unsafe | No conversation in session, sitter required, therapist and prescriber item on the checklist |
| Review becomes a chore | The owner approves everything without reading, or stops uploading | Grouping by type, bulk approval, review switched off per kind once the reject rate is low, the quality counts to show when that is |
| A deleted item leaks back in | The owner removed something and the AI still uses it | One shared filter, a test per reader, the fingerprint warning when it is proposed again |
| Breadth before depth | Many shallow tools and no working core | Stage gates, one milestone per session |
| Building instead of using | The project stands in for the work | Two-week use gates |
| Sensitive data leaks | Serious personal harm | Section 13, M32 before hosting |
| Cost of conversation | Every reply carries context | Caching, a token budget, usage stored on every run |

---

## 16. Open questions for the owner

Each has a default, so nothing blocks unless marked.

| Question | Default if unanswered |
| --- | --- |
| **Embedding provider** (blocks M6-T7) | None. This must be chosen. |
| **Approve the six enum additions in section 3** (blocks M6R, M8, M13, M16, M24) | None. Needs approval. |
| Which source kinds are reviewed before commit | All of them, until the owner switches one off. |
| Should a short conversation batch need a full review | Yes for now. Revisit at the Stage B gate. |
| How long soft-deleted items are kept | Until the owner purges them. |
| Hosted or local | Local through Stage C. Decide before M30. |
| Does Ljós ever reach out first | No. Owner-set reminders only. |
| Playback load | One per reply, three per conversation, the rest in "What Ljós noted". |
| How long "not now" lasts | Until the owner raises the topic. "Never" is permanent. |
| May Ljós voice a hypothesis nobody has stated | Yes, worded as a guess, with the evidence one tap away, and never in quiet state. |
| Text or voice | Text until M31. |
| Where he sits inside a tool | Bottom corner, one click to open. |
| His palette and rendering | The living tissue tokens, with the spore green glow. |
| Which body series to track | None until the owner switches one on. |
| Crisis lines and contacts | The owner enters and checks their own in M9. |
| Does the therapist see briefs directly | No. The owner shares a PDF. |
| The v1 open questions | Still open: sessions in English, a third voice, the order of life areas, scorecard targets, provider retention. |
| Is Ljós the same for other users one day | Not decided. Out of scope here. |
