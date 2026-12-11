# The Neo4j decision point (M29-T4)

Written by Claude Code on 2026-12-11 for the owner. This is evidence and a
recommendation. **The decision is the owner's, and nothing has been built either way.**

## What the plans ask

- v1: "Add Neo4j as a read-only copy if path queries against Postgres have become hard
  to maintain, or if chat needs free-form graph queries. The work is a projector that
  upserts nodes and relationships by id after each commit, a full rebuild command, and
  a second `GraphStore` implementation."
- v2: "Neo4j stays out. The decision point in v1 moves to M29." M29 is done "when the
  owner has decided on Neo4j".

So there are two tests: are path queries hard to maintain, and does chat need free-form
graph queries.

## Test 1: are path queries against Postgres hard to maintain?

There are no path queries against Postgres. Every graph read goes through `GraphStore`
(`backend/atlas/graph/store.py`, 278 lines), which loads one owner's live graph into
memory and answers from there. No file in `backend/atlas` contains a recursive SQL
query.

| What reads the graph | How |
| --- | --- |
| "What connects these two" on the map | `GraphStore.connections`: about 40 lines of Python, every simple path of up to three steps, never through the owner's own node |
| The evidence panel, Ljós's retrieval, placing a new concept | `GraphStore.neighbours`: a dictionary look-up |
| Patterns, tensions, blind spots, themes | The analysis jobs (`backend/atlas/analysis`, about 1,200 lines), over the same in-memory graph |
| The network view (M29-T3) | `GraphStore.nodes` and `edges` |

39 files use `GraphStore` and none reaches past it. The graph store has been touched by
five commits in all and the path search by two, and the path search has its own tests
(`backend/tests/test_connections.py`).

A timing on an invented graph (random nodes and relationships made in a script; no
database and no owner data), on this machine:

| Size | Build in memory | "What connects" (3 steps), median | 95th | Worst of 200 |
| --- | --- | --- | --- | --- |
| 3,000 concepts, 9,000 relationships | 98 ms | 0.17 ms | 0.29 ms | 0.52 ms |
| 10,000 concepts, 30,000 relationships | 371 ms | 0.24 ms | 0.59 ms | 1.60 ms |
| 30,000 concepts, 90,000 relationships | 1,200 ms | 0.25 ms | 0.53 ms | 0.78 ms |

The v1 plan estimates "a few thousand concepts" after a year of weekly sessions. The
first row is that; the last is ten times it. The cost that grows is loading the graph
from Postgres for each request, which this timing does not include; the build column is
the in-memory part of it. That cost would be met by caching the loaded graph, not by a
second database.

Not measured: the load from Postgres at these sizes, and the analysis jobs at these
sizes. Neither was run against a large database tonight.

**Finding: no.** Path queries are not hard to maintain, because they are not SQL.

## Test 2: does chat need free-form graph queries?

No. Ljós's retrieval (`backend/atlas/companion/retrieval.py`) is fixed code: a search by
meaning and by name, then each found concept's nearest neighbours through
`GraphStore.neighbours`. The model never writes a query. Rule 14 needs every claim to
cite items that code can check, and a fixed retrieval is what makes that check simple.
Nothing in M26 to M29, and nothing planned in Stage I, asks for the model to query the
graph itself.

**Finding: no.**

## What adding Neo4j would cost

- A second service to run, back up, secure and pay for. The owner must approve any
  service (CLAUDE.md).
- A projector after every commit, a rebuild command and a second `GraphStore`, all of
  which must honour the same rules: a soft-deleted item is invisible (rule 19), review
  holds items back (rule 18), and one owner never sees another's rows. Postgres enforces
  the last with row-level security; Neo4j Community has no equivalent, so it would be
  enforced in code or by one database per owner.
- A copy that can lag or drift from Postgres, which rule 1 calls the only source of
  truth.

## What it would give

- Cypher for ad hoc questions, and the Neo4j browser to look around in.
- Graph algorithms (centrality, communities) ready-made. The analysis jobs already find
  themes with their own code.

## Recommendation

**Do not add Neo4j now.** Neither of the plan's two conditions is met, the graph fits in
memory many times over, and the cost is a second service and a second place for the
deletion and privacy rules to hold. `GraphStore` stays the only way to the graph, so
the option stays open at the same price as today.

Look again if one of these becomes true:

1. An owner's graph passes about 50,000 concepts, or loading it for a request takes
   longer than about 200 ms after caching has been tried.
2. A feature needs paths longer than three or four steps, or pattern matching that is
   awkward in Python.
3. The owner wants to explore the graph by hand with a query language.

## What the owner is asked

One of:

- **Stay out.** Record it as a decision; M29 is then done.
- **Add it as a read-only copy.** That is a new milestone: a service to choose and run,
  the projector, the rebuild command and the second `GraphStore`.
- **Ask for more evidence first**, for example the Postgres load time at 10,000 and
  30,000 concepts on the scratch database.
