"""Insights: what was written for the owner from the atlas (plan v2 sections 6B and 7).

Read only, but for one route that asks the worker to write a session's summary again.
An insight is shown with what each paragraph rests on, and a paragraph whose ground
the owner has since deleted is held back (rule 19).
"""

import datetime
import uuid
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.analysis import derived
from atlas.api.deps import AuthDep, DbDep, SettingsDep
from atlas.api.errors import ApiError
from atlas.api.routes.map import GraphDep
from atlas.db.models import HomeworkItem, Insight, Run, Source, Statement
from atlas.domain import rules
from atlas.domain.generated.vocabulary import SpeakerRole, Status
from atlas.graph.store import GraphStore
from atlas.insights import body, runner, summary
from atlas.insights.body import DERIVED, EDGE, HOMEWORK, NODE, STATEMENT, Paragraph, Ref
from atlas.logging import get_logger

router = APIRouter(tags=["insights"])
log = get_logger("atlas.api.insights")

InsightKind = Literal[
    "session_summary", "session_brief", "weekly_review", "monthly_review", "pattern_card", "digest"
]


class InsightCited(BaseModel):
    """One thing a paragraph rests on, with enough to show it and to open it."""

    kind: Literal["statement", "node", "edge", "derived", "homework"]
    id: uuid.UUID
    # A statement's quote, a concept's or a derived item's name, a homework's text.
    text: str
    # For a statement: who said it, and where it is in its source's transcript.
    speaker_role: SpeakerRole | None = None
    source_id: uuid.UUID | None = None
    segment_id: uuid.UUID | None = None
    # For a concept, a relationship or a derived item: its plain-language label.
    status_line: str | None = None
    is_hypothesis: bool = False
    # For homework: the date it is meant for, if it has one.
    due_on: datetime.date | None = None


class InsightParagraph(BaseModel):
    # Its place among the stored paragraphs, held-back ones counted: what a flag names.
    index: int
    text: str
    section: str | None
    # `hypothesis` or `observed` when the paragraph is a claim nobody stated.
    label: str | None
    cited: list[InsightCited]


class InsightOut(BaseModel):
    id: uuid.UUID
    kind: InsightKind
    source_id: uuid.UUID | None
    period_from: datetime.datetime | None
    period_to: datetime.datetime | None
    written_at: datetime.datetime
    # The model that wrote it; empty when code built it.
    model: str | None
    paragraphs: list[InsightParagraph]
    # Paragraphs not shown because something they rest on has been deleted.
    held_back: int


class SummaryState(BaseModel):
    """Where a session's summary stands."""

    summary: InsightOut | None
    # A summary is being written, or waits to be.
    pending: bool


def _status(status: str) -> tuple[str, bool]:
    value = Status(status)
    return rules.status_line(value), value is Status.HYPOTHESIS


def cited_out(db: Session, graph: GraphStore, refs: list[Ref]) -> dict[Ref, InsightCited]:
    """What to show for each live reference. One that is gone has no entry."""
    out: dict[Ref, InsightCited] = {}
    by_kind: dict[str, list[uuid.UUID]] = {}
    for ref in refs:
        by_kind.setdefault(ref.kind, []).append(ref.id)
    if STATEMENT in by_kind:
        for row in db.scalars(select(Statement).where(Statement.id.in_(by_kind[STATEMENT]))):
            out[Ref(STATEMENT, row.id)] = InsightCited(
                kind="statement",
                id=row.id,
                text=row.quote,
                speaker_role=SpeakerRole(row.speaker_role),
                source_id=row.source_id,
                segment_id=row.segment_id,
            )
    for node_id in by_kind.get(NODE, []):
        node = graph.node(node_id)
        if node is not None:
            line, guess = _status(node.status)
            out[Ref(NODE, node_id)] = InsightCited(
                kind="node", id=node_id, text=node.name, status_line=line, is_hypothesis=guess
            )
    for edge_id in by_kind.get(EDGE, []):
        edge = graph.edge(edge_id)
        if edge is None:
            continue
        first, second = graph.node(edge.from_id), graph.node(edge.to_id)
        if first is not None and second is not None:
            line, guess = _status(edge.status)
            out[Ref(EDGE, edge_id)] = InsightCited(
                kind="edge",
                id=edge_id,
                text=f"{first.name} → {second.name}",
                status_line=line,
                is_hypothesis=guess,
            )
    if DERIVED in by_kind:
        wanted = set(by_kind[DERIVED])
        for item in derived.load(db, graph):
            if item.id in wanted:
                line, guess = _status(item.status)
                out[Ref(DERIVED, item.id)] = InsightCited(
                    kind="derived",
                    id=item.id,
                    text=item.name,
                    status_line=line,
                    is_hypothesis=guess,
                )
    if HOMEWORK in by_kind:
        for item_row in db.scalars(
            select(HomeworkItem).where(HomeworkItem.id.in_(by_kind[HOMEWORK]))
        ):
            out[Ref(HOMEWORK, item_row.id)] = InsightCited(
                kind="homework", id=item_row.id, text=item_row.text, due_on=item_row.due_on
            )
    return out


def insight_out(db: Session, graph: GraphStore, insight: Insight) -> InsightOut:
    paragraphs: list[Paragraph] = body.from_json(insight.body)
    shown = cited_out(db, graph, body.all_cited(paragraphs))
    visible = [
        (index, p) for index, p in enumerate(paragraphs) if all(ref in shown for ref in p.cited)
    ]
    run = db.get(Run, insight.run_id)
    return InsightOut(
        id=insight.id,
        kind=insight.kind,
        source_id=insight.source_id,
        period_from=insight.period_from,
        period_to=insight.period_to,
        written_at=insight.created_at,
        model=run.model if run is not None else None,
        paragraphs=[
            InsightParagraph(
                index=index,
                text=p.text,
                section=p.section,
                label=p.label,
                cited=[shown[r] for r in p.cited],
            )
            for index, p in visible
        ],
        held_back=len(paragraphs) - len(visible),
    )


@router.get("/insights")
def list_insights(
    db: DbDep,
    graph: GraphDep,
    kind: InsightKind | None = None,
    source_id: uuid.UUID | None = None,
) -> list[InsightOut]:
    """Insights, newest first."""
    query = select(Insight).order_by(Insight.created_at.desc(), Insight.id.desc())
    if kind is not None:
        query = query.where(Insight.kind == kind)
    if source_id is not None:
        query = query.where(Insight.source_id == source_id)
    return [insight_out(db, graph, insight) for insight in db.scalars(query)]


@router.get("/insights/{insight_id}")
def get_insight(insight_id: uuid.UUID, db: DbDep, graph: GraphDep) -> InsightOut:
    insight = db.get(Insight, insight_id)
    if insight is None:
        raise ApiError(404, "insight_not_found", "No such insight.")
    return insight_out(db, graph, insight)


def _session(db: Session, source_id: uuid.UUID) -> Source:
    source = db.get(Source, source_id)
    if source is None:
        raise ApiError(404, "source_not_found", "No such source.")
    if not summary.is_session(source):
        raise ApiError(422, "not_a_session", "Only a therapy session has a summary.")
    return source


def _summary_state(db: Session, graph: GraphStore, source: Source) -> SummaryState:
    insight = db.scalars(
        select(Insight).where(Insight.kind == summary.KIND, Insight.source_id == source.id)
    ).first()
    return SummaryState(
        summary=insight_out(db, graph, insight) if insight is not None else None,
        pending=runner.pending(db, summary.KIND, (runner.SOURCE_KEY, source.id)),
    )


@router.get("/sources/{source_id}/summary")
def get_summary(source_id: uuid.UUID, db: DbDep, graph: GraphDep) -> SummaryState:
    """The summary of a therapy session, if one has been written."""
    return _summary_state(db, graph, _session(db, source_id))


@router.post("/sources/{source_id}/summary", status_code=202)
def write_summary(
    source_id: uuid.UUID, auth: AuthDep, db: DbDep, graph: GraphDep, settings: SettingsDep
) -> SummaryState:
    """Ask for the summary to be written again, from what the session holds now."""
    source = _session(db, source_id)
    queued = runner.enqueue_summary(db, auth.user_id, source, settings, asked=True)
    log.info("insight.summary_asked", source_id=str(source.id), queued=queued)
    return _summary_state(db, graph, source)
