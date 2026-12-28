# Mental Atlas

A personal mental health space: Ljós the companion, the atlas behind him, and the tools around them.
Specification: `docs/plan/IMPLEMENTATION_PLAN_V2.md` for the build order and all new
work; `docs/plan/IMPLEMENTATION_PLAN.md` (v1) for the atlas internals. Where they
disagree, v2 wins. Read the section you are working on before changing code.

## State
- Current state and next task: `docs/PROGRESS.md`
- Decisions and deviations: `docs/DECISIONS.md`
- Vocabulary: `ontology/atlas.yaml` (readable copy: `docs/ONTOLOGY.md`)
- The companion's scope: `docs/LJOS.md`
- Ideas kept for later, not planned: `docs/plan/IDEAS.md`
- A point on the map is a "rune" to the owner; `Node` and `Landmark` in code (D-078)

## Session routine
- Start every session with /session-start.
- End every session, and before context is compacted, with /session-end.
- Once the session's work is merged, give the owner the prompt for the next chat
  (step 5 of /session-end).
- One task per commit. Prefix the message with the task id (M2-T3: ...).

## Commands
- make dev            start API, worker, web, Postgres, MinIO
- make verify         lint, types, tests, generated-file check; must pass before every commit
- make generate       regenerate code from the vocabulary and the API schema
- make migrate        apply migrations
- make eval           live extraction scorecard; costs money, ask first
- make eval-fake      scorecard with expected output replayed; no outside call
- make eval-companion live companion scorecard (from M11); costs money, ask first
- make eval-safety    live safety scorecard (from M9); costs money, ask first
- make eval-analysis  live analysis scorecard (from M17); costs money, ask first
- make e2e            browser tests on a scratch stack with fake providers; never the development stack
- make phone-ios / phone-android   build the phone app and open it in Xcode / Android Studio (docs/PHONE.md)
- make phone-serve    answer phones on the home network over https
- make smoke          one live call per provider adapter; costs money, ask first

## Layout
- backend/atlas: api, domain (generated models, rules), db, pipeline, providers, graph
- web/src: map, sources, generated API client; native (what only the phone app has), shell
- web/ios, web/android: the phone app's projects (D-181)
- evals: synthetic fixtures and scorecard

## Working in this repository
- The Bash deny rules block any shell command whose text names the local env file or `data/`,
  heredocs included. Write such files with the editor tools.
- Tests use the `atlas_test` database; `make infra` must be running.

## Rules that must never be broken
1. Postgres is the only source of truth.
2. Every table has user_id and a row-level security policy.
3. Every atlas write carries a run_id. Retraction must stay exact. Deleting one item
   is a soft delete (`deleted_at`). Read live rows only through the shared filter.
4. The pipeline never changes meaning in place. Only the owner edits or deletes an
   item, and every change is logged.
5. Never hand-edit generated files. Change ontology/atlas.yaml and run make generate.
6. Vocabulary changes need the owner's approval.
7. Every provider call goes through its interface. Tests use the fakes.
8. Pipeline stages are idempotent and versioned.
9. Never log, print or commit transcript text, quotes, or model input or output.
   One exception, allowed by the owner (D-193): `make eval NAMES=1` lists what the
   invented sessions left, in a scratch database. Never anything of the owner's.
10. Never read data/ or .env. Use only invented fixtures.
11. AI inferences are stored and shown as hypotheses. The AI never creates a diagnosis.
12. The companion path reads the atlas and never writes it.
13. Ljós's words never become evidence. Neither do an author's.
14. Every claim Ljós makes about the owner cites atlas items or signals, and code
    checks the citations.
15. Signals are never inferred. A model never writes a signal row.
16. The safety check runs before any model reply and cannot be turned off by a prompt.
17. Nothing on screen measures attendance.
18. While review is on for a source kind, no item from that kind reaches layers 2 to 4
    without the owner's commit.
19. A soft-deleted item is invisible to the map, `GraphStore`, matching, retrieval,
    analysis jobs, insights and every model context. One shared filter in the db
    layer enforces this, and no query bypasses it.
20. Only the owner edits or deletes an item. Every edit and delete is logged with
    before and after values.

## Scope
- Build one milestone at a time, in the order of section 11 of
  docs/plan/IMPLEMENTATION_PLAN_V2.md.
- Do not start past a stage gate until the owner says so.
- If a plan is silent, choose the simplest option that keeps later
  milestones possible and log it in docs/DECISIONS.md.
- If a plan seems wrong, stop and ask the owner. Do not work around it.

## Ask the owner before
- Changing the vocabulary, the four layers or a settled decision
- Adding anything that must be run or paid for as a service
- Running make eval, any other live scorecard, or any live provider call
- Deleting a migration or rewriting git history
- Changing the persona file
- Changing any safety script or threshold
- Adding a notification
