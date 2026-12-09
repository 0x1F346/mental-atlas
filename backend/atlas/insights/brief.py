"""The brief before a session (M20-T4; plan v2 section 9.4, "Before a session").

Built by code from the atlas since the last session, with no model call:

- what came up: the concepts the owner's own words touched most since then, each with
  a couple of the statements behind it;
- what was found: patterns, tensions and blind spots first found since then, each
  worded and labelled as the guess or observation it is (rule 11);
- homework still open;
- what the owner flagged to bring to therapy.

Every paragraph cites what it rests on, and one whose ground is deleted later is held
back when the brief is read (rule 19). The words are plain and say nothing about what
anything means. The owner's own edited text is kept on the appointment, apart from
this: building again never touches it.
"""

import datetime
import uuid
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.analysis import derived
from atlas.db.models import Evidence, Source, Statement, TherapyAppointment
from atlas.domain.generated.vocabulary import (
    NodeType,
    SourceKind,
    SourceStatus,
    SpeakerRole,
    Status,
)
from atlas.graph.store import GraphStore
from atlas.insights.body import DERIVED, HOMEWORK, NODE, STATEMENT, Paragraph, Ref
from atlas.therapy import homework

KIND = "session_brief"
# The parts of a brief, in the order they are shown.
SINCE, FOUND, TO_DO, FLAGGED = "since", "found", "homework", "flagged"
SECTIONS = (SINCE, FOUND, TO_DO, FLAGGED)
# With no earlier session, the brief looks this far back.
FALLBACK = datetime.timedelta(days=28)
MAX_CAME_UP = 6
MAX_QUOTES = 2
MAX_FOUND = 6
FOUND_WORDS = {
    NodeType.PATTERN.value: "pattern",
    NodeType.TENSION.value: "tension",
    NodeType.BLIND_SPOT.value: "blind spot",
}


@dataclass(frozen=True)
class Period:
    start: datetime.datetime
    end: datetime.datetime
    # The session the period starts after, when there is one.
    last_session_id: uuid.UUID | None


def period(session: Session, appointment: TherapyAppointment, now: datetime.datetime) -> Period:
    """From the last session before this appointment until now, or until the
    appointment when it is already behind."""
    end = min(appointment.at, now)
    last = session.scalars(
        select(Source)
        .where(
            Source.kind == SourceKind.THERAPY_SESSION.value,
            Source.status == SourceStatus.READY.value,
            Source.occurred_at < end,
            Source.id.is_distinct_from(appointment.source_id),
        )
        .order_by(Source.occurred_at.desc(), Source.id.desc())
    ).first()
    if last is None:
        return Period(end - FALLBACK, end, None)
    return Period(last.occurred_at, end, last.id)


def _times(count: int) -> str:
    return "once" if count == 1 else "twice" if count == 2 else f"{count} times"


def came_up(session: Session, graph: GraphStore, span: Period) -> list[Paragraph]:
    """The concepts the owner's own statements touched since the last session, the
    most-touched first, each with its latest statements."""
    said = [Statement.said_at > span.start, Statement.said_at <= span.end]
    if span.last_session_id is not None:
        # A session's statements carry the session's own time: what was said in the
        # last session is not "since" it.
        said.append(Statement.source_id != span.last_session_id)
    rows = session.execute(
        select(Evidence.target_id, Statement.id, Statement.said_at)
        .join(Statement, Statement.id == Evidence.statement_id)
        .where(
            Evidence.target_kind == "node",
            Statement.speaker_role == SpeakerRole.SELF.value,
            *said,
        )
        .order_by(Statement.said_at.desc(), Statement.id.desc())
    ).all()
    behind: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for node_id, statement_id, _ in rows:
        if statement_id not in behind[node_id]:
            behind[node_id].append(statement_id)
    found = []
    for node_id, statements in behind.items():
        node = graph.node(node_id)
        if node is not None and not node.is_self:
            found.append((node, statements))
    found.sort(key=lambda pair: (-len(pair[1]), pair[0].name.casefold(), str(pair[0].id)))
    paragraphs = []
    for node, statements in found[:MAX_CAME_UP]:
        guess = node.status == Status.HYPOTHESIS.value
        text = f"“{node.name}” came up {_times(len(statements))}."
        if guess:
            # The concept itself is a guess the atlas made from what was said.
            text = f"A guess from what was said: {text}"
        paragraphs.append(
            Paragraph(
                text=text,
                cited=(Ref(NODE, node.id), *(Ref(STATEMENT, s) for s in statements[:MAX_QUOTES])),
                section=SINCE,
                label=Status.HYPOTHESIS.value if guess else None,
            )
        )
    return paragraphs


def newly_found(session: Session, graph: GraphStore, span: Period) -> list[Paragraph]:
    """Patterns, tensions and blind spots first found since the last session."""
    items = [
        item
        for item in derived.load(session, graph)
        if item.created_at is not None and span.start < item.created_at <= span.end
    ]
    items.sort(key=lambda item: (item.type, item.name.casefold(), str(item.id)))
    paragraphs = []
    for item in items[:MAX_FOUND]:
        what = FOUND_WORDS.get(item.type, "pattern")
        guess = item.status == Status.HYPOTHESIS.value
        lead = f"A possible {what}, a guess" if guess else f"A {what} seen in what was said"
        paragraphs.append(
            Paragraph(
                text=f"{lead}: {item.name}.",
                cited=(Ref(DERIVED, item.id),),
                section=FOUND,
                label=item.status,
            )
        )
    return paragraphs


def open_homework(session: Session) -> list[Paragraph]:
    return [
        Paragraph(text=item.text, cited=(Ref(HOMEWORK, item.id),), section=TO_DO)
        for item in homework.listing(session, homework.OPEN)
    ]


def build(
    session: Session, graph: GraphStore, appointment: TherapyAppointment, now: datetime.datetime
) -> tuple[Period, list[Paragraph]]:
    """The brief for one appointment, from the atlas as it is now."""
    span = period(session, appointment, now)
    paragraphs = [
        *came_up(session, graph, span),
        *newly_found(session, graph, span),
        *open_homework(session),
    ]
    return span, paragraphs
