"""Fingerprints: how a decision or an edit finds its item again after a reprocess.

Reprocessing a source retracts and recreates its rows, so decisions are kept apart
from the rows they act on and matched back by fingerprint (plan v2 section 6A):

- a statement: its source and quote span;
- a concept: its type and normalised name;
- a relationship: its type and the fingerprints of both ends;
- a proposed change: what it does, and the id of the item, which a reprocess of the
  proposing source leaves alone.

Stored as a hash, so the fingerprint itself holds no content.
"""

import hashlib
import uuid

from atlas.domain.text import normalize_name


def _hash(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:40]


def statement_fingerprint(source_id: uuid.UUID | str, start_char: int, end_char: int) -> str:
    return _hash("statement", str(source_id), str(start_char), str(end_char))


def node_fingerprint(node_type: str, name: str) -> str:
    return _hash("node", node_type, normalize_name(name))


def edge_fingerprint(edge_type: str, from_fingerprint: str, to_fingerprint: str) -> str:
    return _hash("edge", edge_type, from_fingerprint, to_fingerprint)


def change_fingerprint(action: str, target_id: str, to: str) -> str:
    return _hash("change", action, target_id, to)


def evidence_fingerprint(statement: str, target: str, stance: str) -> str:
    """An evidence link: its statement's and its target's fingerprints, and its stance."""
    return _hash("evidence", statement, target, stance)
