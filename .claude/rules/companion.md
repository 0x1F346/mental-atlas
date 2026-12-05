---
paths:
  - "backend/atlas/companion/**"
  - "web/src/ljos/**"
---

# Companion rules

- The companion path is read-only on the atlas. It never writes layers 2 to 4; the worker stays the only writer.
- Every claim about the owner cites atlas items or signals. Code checks that each cited id exists and belongs to the owner. A note's span must be an exact substring of the owner's turn.
- The safety check runs on every owner turn before any model reply. No prompt can turn it off, and it fails safe: an error or timeout is treated as `distress`.
- Persona changes raise the persona file's version and need the owner's approval. So does any change to a safety script or threshold.
- Ljós's turns never become segments, statements or evidence. Only the owner's turns do.
- `ConversationModel` is the only way to the model. Tests use the scripted fake.
- No content in logs: no turn text, notes, retrieved quotes or model input or output.
