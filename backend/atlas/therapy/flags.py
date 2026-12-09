"""Things to bring to therapy (M20-T6; plan v2 section 9.4).

A flag is the owner's own mark on something they want to bring up with their
therapist: a concept, a relationship, a statement, a pattern, tension or blind spot,
or one line of a summary. It points at the thing and copies none of it. A flag whose
thing is gone, or deleted by the owner, shows nothing and is left out everywhere
(rule 19); it is not removed, so restoring the thing brings the flag back.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import Insight, TherapyFlag
from atlas.graph.store import GraphStore
from atlas.insights import body
from atlas.insights.body import DERIVED, EDGE, NODE, STATEMENT, Paragraph, Ref
from atlas.therapy.errors import TherapyError

INSIGHT = "insight"
KINDS = (NODE, EDGE, STATEMENT, DERIVED, INSIGHT)
MAX_NOTE_CHARS = 1000


@dataclass(frozen=True)
class Target:
    """What a flag points at, as it is now."""

    # What stands behind it: the thing itself, or what a summary's line cites.
    refs: tuple[Ref, ...]
    # For a line of a summary: the line, and the summary it is in.
    paragraph: Paragraph | None = None
    insight: Insight | None = None


def _note(note: str) -> str:
    if len(note) > MAX_NOTE_CHARS:
        raise TherapyError("note_too_long", "That note is too long.")
    return note.strip()


def target(
    session: Session, graph: GraphStore, kind: str, target_id: uuid.UUID, part: int | None
) -> Target | None:
    """The live thing a flag points at, or None when it is gone or deleted."""
    if kind == INSIGHT:
        insight = session.get(Insight, target_id)
        if insight is None or part is None:
            return None
        paragraphs = body.from_json(insight.body)
        if not 0 <= part < len(paragraphs):
            return None
        paragraph = paragraphs[part]
        if body.live(session, graph, paragraph.cited) != set(paragraph.cited):
            return None
        return Target(paragraph.cited, paragraph, insight)
    ref = Ref(kind, target_id)
    return Target((ref,)) if body.live(session, graph, [ref]) else None


def get(session: Session, flag_id: uuid.UUID) -> TherapyFlag:
    row = session.get(TherapyFlag, flag_id)
    if row is None:
        raise TherapyError("flag_not_found", "No such flag.", status=404)
    return row


def put(
    session: Session,
    graph: GraphStore,
    user_id: uuid.UUID,
    *,
    kind: str,
    target_id: uuid.UUID,
    part: int | None = None,
    note: str | None = None,
) -> TherapyFlag:
    """Flag one thing, or change the note on its open flag. One open flag per thing."""
    if kind not in KINDS or (kind == INSIGHT) != (part is not None):
        raise TherapyError("target_unknown", "That cannot be flagged.")
    if target(session, graph, kind, target_id, part) is None:
        raise TherapyError("target_not_found", "There is no such thing to flag.", status=404)
    same = [TherapyFlag.target_kind == kind, TherapyFlag.target_id == target_id]
    same.append(TherapyFlag.part.is_(None) if part is None else TherapyFlag.part == part)
    row = session.scalars(
        select(TherapyFlag).where(*same, TherapyFlag.resolved_at.is_(None))
    ).first()
    if row is None:
        row = TherapyFlag(user_id=user_id, target_kind=kind, target_id=target_id, part=part)
        session.add(row)
    if note is not None:
        row.note = _note(note)
    session.flush()
    return row


def change(
    session: Session, row: TherapyFlag, *, note: str | None = None, resolved: bool | None = None
) -> TherapyFlag:
    if note is not None:
        row.note = _note(note)
    if resolved is True and row.resolved_at is None:
        row.resolved_at = session.scalar(select(func.now()))
    elif resolved is False and row.resolved_at is not None:
        raise TherapyError("flag_closed", "Flag it again instead.", status=409)
    session.flush()
    return row


def remove(session: Session, row: TherapyFlag) -> None:
    session.delete(row)
    session.flush()


def open_flags(session: Session, graph: GraphStore) -> list[tuple[TherapyFlag, Target]]:
    """The flags still to be brought up whose thing is live, oldest first."""
    rows = session.scalars(
        select(TherapyFlag)
        .where(TherapyFlag.resolved_at.is_(None))
        .order_by(TherapyFlag.created_at, TherapyFlag.id)
    )
    found = []
    for row in rows:
        there = target(session, graph, row.target_kind, row.target_id, row.part)
        if there is not None:
            found.append((row, there))
    return found
