---
paths:
  - "backend/atlas/signals/**"
---

# Signals rules

- Signals are entered by the owner or imported from the owner's files, never inferred. A model never writes a signal row.
- `dose_text` is stored exactly as typed. Code never parses, converts or compares doses.
- No advice: no dosing, no interaction data, no conclusions drawn from a series.
- Signals are not graph nodes. A free-text note on a signal becomes its own source and goes through the pipeline.
- Importers are idempotent: importing the same file twice adds no duplicate points.
