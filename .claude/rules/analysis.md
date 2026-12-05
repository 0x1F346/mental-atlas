---
paths:
  - "backend/atlas/analysis/**"
  - "backend/atlas/insights/**"
---

# Analysis and insights rules

- Derived output replaces its own earlier run, keyed by run. Re-running a job leaves identical row counts.
- Nothing is stored without citations. Every theme, pattern, tension, blind spot and insight paragraph cites the ids it rests on.
- Read the graph only through `GraphStore`, which applies the live-rows filter. Soft-deleted items never reach a job.
- Derived items are hypotheses or observations and carry their label wherever they are shown.
