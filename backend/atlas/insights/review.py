"""Weekly and monthly reviews (plan v2 section 9.12; M28-T2).

"Each says what came up, what changed, what was practised, and one thing to consider,
with citations throughout."

A review is built in code from the atlas as it is; no model is called. Every paragraph
cites what it rests on, and one that could cite nothing is not written. What a job
worked out and nobody said is called a guess where it stands. Nothing in a review
counts how often the owner did anything (rule 17): a practice is named, never tallied.
"""

import dataclasses
import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.analysis import derived
from atlas.db.models import Experiment, Practice, PracticeSession, Statement
from atlas.domain.generated.vocabulary import NodeType, SpeakerRole, Status
from atlas.graph.store import GraphStore
from atlas.insights import brief
from atlas.insights.body import DERIVED, NODE, STATEMENT, Paragraph, Ref

WEEKLY, MONTHLY = "weekly_review", "monthly_review"
KINDS = (WEEKLY, MONTHLY)
SPANS = {WEEKLY: datetime.timedelta(days=7), MONTHLY: datetime.timedelta(days=30)}
CAME_UP, CHANGED, PRACTISED, CONSIDER = "came_up", "changed", "practised", "consider"
SECTIONS = (CAME_UP, CHANGED, PRACTISED, CONSIDER)
MAX_NEW = 6
MAX_PRACTISED = 6
MAX_QUOTES = 2
# Which kind of finding is offered first as the one thing to consider.
_CONSIDER_ORDER = (NodeType.TENSION.value, NodeType.BLIND_SPOT.value, NodeType.PATTERN.value)
_CONSIDER_WORDS = {
    NodeType.TENSION.value: "tension",
    NodeType.BLIND_SPOT.value: "blind spot",
    NodeType.PATTERN.value: "pattern",
}


def span_of(kind: str, end: datetime.datetime) -> brief.Period:
    return brief.Period(end - SPANS[kind], end, None)


def came_up(session: Session, graph: GraphStore, span: brief.Period) -> list[Paragraph]:
    """The concepts the owner's own words touched in the period, most-touched first."""
    return [
        dataclasses.replace(paragraph, section=CAME_UP)
        for paragraph in brief.came_up(session, graph, span)
    ]


def changed(session: Session, graph: GraphStore, span: brief.Period) -> list[Paragraph]:
    """What is new: concepts first seen in the period, and what the analysis first
    found in it."""
    fresh = [
        node
        for node in graph.nodes()
        if not node.is_system
        and not node.is_self
        and node.first_seen_at is not None
        and span.start < node.first_seen_at <= span.end
    ]
    fresh.sort(key=lambda node: (-node.evidence_count, node.name.casefold(), str(node.id)))
    paragraphs = []
    for node in fresh[:MAX_NEW]:
        guess = node.status == Status.HYPOTHESIS.value
        text = f"“{node.name}” came up for the first time."
        if guess:
            text = f"A guess from what was said: {text}"
        paragraphs.append(
            Paragraph(
                text=text,
                cited=(Ref(NODE, node.id),),
                section=CHANGED,
                label=Status.HYPOTHESIS.value if guess else None,
            )
        )
    paragraphs += [
        dataclasses.replace(paragraph, section=CHANGED)
        for paragraph in brief.newly_found(session, graph, span)
    ]
    return paragraphs


def _said_in(session: Session, source_ids: list[uuid.UUID]) -> list[Ref]:
    """The owner's own statements from these sources, latest first."""
    if not source_ids:
        return []
    found = session.scalars(
        select(Statement.id)
        .where(
            Statement.source_id.in_(source_ids),
            Statement.speaker_role == SpeakerRole.SELF.value,
        )
        .order_by(Statement.said_at.desc(), Statement.id.desc())
        .limit(MAX_QUOTES)
    )
    return [Ref(STATEMENT, statement_id) for statement_id in found]


def practised(session: Session, graph: GraphStore, span: brief.Period) -> list[Paragraph]:
    """The practices done and the experiments closed in the period, each named once.
    One is written only when something in the atlas stands behind it: the coping tool
    the practice is linked to, or what the owner said in their note."""
    rows = session.execute(
        select(Practice, PracticeSession.note_source_id)
        .join(PracticeSession, PracticeSession.practice_id == Practice.id)
        .where(
            PracticeSession.started_at > span.start,
            PracticeSession.started_at <= span.end,
            # One that was started and left is not something the owner did.
            PracticeSession.ended_at.is_not(None),
        )
        .order_by(PracticeSession.started_at, PracticeSession.id)
    ).all()
    notes: dict[uuid.UUID, list[uuid.UUID]] = {}
    practices: dict[uuid.UUID, Practice] = {}
    for practice, note_source_id in rows:
        practices[practice.id] = practice
        notes.setdefault(practice.id, [])
        if note_source_id is not None:
            notes[practice.id].append(note_source_id)
    paragraphs = []
    for practice_id, practice in list(practices.items())[:MAX_PRACTISED]:
        cited: list[Ref] = []
        tool = practice.coping_tool_id
        if tool is not None and graph.node(tool) is not None:
            cited.append(Ref(NODE, tool))
        cited += _said_in(session, notes[practice_id])
        if cited:
            paragraphs.append(
                Paragraph(
                    text=f"You did “{practice.title}”.", cited=tuple(cited), section=PRACTISED
                )
            )
    closed = session.scalars(
        select(Experiment)
        .where(
            Experiment.closed_at > span.start,
            Experiment.closed_at <= span.end,
            Experiment.outcome_source_id.is_not(None),
        )
        .order_by(Experiment.closed_at, Experiment.id)
    )
    for experiment in closed:
        assert experiment.outcome_source_id is not None
        cited = _said_in(session, [experiment.outcome_source_id])
        if cited:
            paragraphs.append(
                Paragraph(
                    text=f"You closed the experiment “{experiment.title}” and said how it went.",
                    cited=tuple(cited),
                    section=PRACTISED,
                )
            )
    return paragraphs


def consider(
    session: Session, graph: GraphStore, span: brief.Period, came: list[Paragraph]
) -> list[Paragraph]:
    """One thing, and only one: the latest tension, blind spot or pattern the analysis
    holds, in that order of kind; with none, the concept that came up most."""
    items = [item for item in derived.load(session, graph) if item.type in _CONSIDER_ORDER]
    floor = datetime.datetime.min.replace(tzinfo=datetime.UTC)
    items.sort(
        key=lambda item: (
            _CONSIDER_ORDER.index(item.type),
            -(item.created_at or floor).timestamp(),
            str(item.id),
        )
    )
    if items:
        item = items[0]
        what = _CONSIDER_WORDS[item.type]
        guess = item.status == Status.HYPOTHESIS.value
        lead = f"a possible {what}, a guess" if guess else f"a {what} seen in what was said"
        return [
            Paragraph(
                text=f"One thing to consider, {lead}: {item.name}.",
                cited=(Ref(DERIVED, item.id),),
                section=CONSIDER,
                label=item.status,
            )
        ]
    if came:
        first = came[0]
        node = next((graph.node(ref.id) for ref in first.cited if ref.kind == NODE), None)
        if node is not None:
            return [
                Paragraph(
                    text=f"One thing to consider: what “{node.name}” has been about lately.",
                    cited=first.cited,
                    section=CONSIDER,
                    label=first.label,
                )
            ]
    return []


def build(
    session: Session, graph: GraphStore, kind: str, end: datetime.datetime
) -> tuple[brief.Period, list[Paragraph]]:
    """A review of the period that ends at `end`, from the atlas as it is now. With
    nothing in the period there is no review: the one thing to consider is not offered
    on its own."""
    span = span_of(kind, end)
    came = came_up(session, graph, span)
    body = [*came, *changed(session, graph, span), *practised(session, graph, span)]
    if not body:
        return span, []
    return span, [*body, *consider(session, graph, span, came)]
