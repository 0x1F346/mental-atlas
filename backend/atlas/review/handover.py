"""One file holding a source's review, for the owner to hand to someone they choose (D-199).

It holds what was said, the statements kept from it, everything the reading returned and
the proposal with the owner's decisions so far. It is written only by the owner's own
command, to a path outside version control, and nothing of it is logged.
"""

import json
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import Node, ReviewDecision, Run, Segment, Source, Speaker
from atlas.pipeline.commit import proposal_runs
from atlas.pipeline.stages import Stage

FORMAT = 2


def newest_source(session: Session) -> Source | None:
    """The source whose reading finished last."""
    return session.scalars(
        select(Source)
        .join(Run, Run.source_id == Source.id)
        .where(Run.kind == Stage.CONCEPTS.value, Run.status == "succeeded")
        .order_by(Run.started_at.desc())
    ).first()


def build(session: Session, source: Source) -> dict[str, Any]:
    statements_run, concepts_run, drafts = proposal_runs(session, source)
    assert concepts_run.raw_output is not None
    output: dict[str, Any] = concepts_run.raw_output
    roles = {
        speaker.id: speaker.role
        for speaker in session.scalars(select(Speaker).where(Speaker.source_id == source.id))
    }
    segments = session.scalars(
        select(Segment).where(Segment.source_id == source.id).order_by(Segment.idx)
    )
    joined = [
        uuid.UUID(node["node_id"])
        for node in output.get("proposal", {}).get("nodes", [])
        if not node.get("is_new")
    ]
    existing = list(session.scalars(select(Node).where(Node.id.in_(joined)))) if joined else []
    decisions = session.scalars(
        select(ReviewDecision)
        .where(ReviewDecision.source_id == source.id, ReviewDecision.run_id == concepts_run.id)
        .order_by(ReviewDecision.decided_at)
    )
    return {
        "format": FORMAT,
        "source": {
            "kind": source.kind,
            "title": source.title,
            "occurred_at": source.occurred_at.isoformat(),
            "status": source.status,
        },
        "versions": {
            "statements": statements_run.prompt_version,
            "concepts": concepts_run.prompt_version,
            "model": concepts_run.model,
        },
        "segments": [
            {"id": str(s.id), "idx": s.idx, "role": roles.get(s.speaker_id), "text": s.text}
            for s in segments
        ],
        "statements": drafts,
        # What each window of the first stage answered, and what was refused or asked
        # for again: without it a stretch that left no statement cannot be explained.
        "statements_reading": {
            key: (statements_run.raw_output or {}).get(key) for key in ("calls", "counts")
        },
        "reading": output,
        "joined": [
            {"node_id": str(n.id), "type": n.type, "kind": n.kind, "name": n.name} for n in existing
        ],
        "decisions": [
            {
                "item_kind": d.item_kind,
                "item_key": d.item_key,
                "verdict": d.verdict,
                "reason": d.reason,
                "edited_payload": d.edited_payload,
                "as_new": d.as_new,
            }
            for d in decisions
        ],
    }


def write(document: dict[str, Any], path: Path) -> dict[str, int]:
    """Writes the file, readable by its owner only, and returns counts and no content."""
    text = json.dumps(document, ensure_ascii=False, indent=1, default=str)
    path.touch(mode=0o600, exist_ok=True)
    path.chmod(0o600)
    path.write_text(text, encoding="utf-8")
    proposal = document["reading"].get("proposal", {})
    return {
        "segments": len(document["segments"]),
        "statements": len(document["statements"]),
        "runes": len(proposal.get("nodes", [])),
        "connections": len(proposal.get("edges", [])),
        "decisions": len(document["decisions"]),
    }
