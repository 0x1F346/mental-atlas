"""What was drawn from a source, placed on its transcript (D-025, M20-T2).

For each transcript line: the spans that became statements, and the concepts those
statements are evidence for. Only what is in the atlas now is here: a source that
waits for review has nothing, and a deleted item is not counted (rule 19). The
transcript's own text stays in the transcript route; this one holds only places and names.
"""

import uuid

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from atlas.api.deps import DbDep
from atlas.api.routes.map import GraphDep, NodeSummary, summary_of
from atlas.api.routes.sources import _source
from atlas.db.models import Evidence, Segment, Statement

router = APIRouter(tags=["sources"])


class QuoteSpan(BaseModel):
    """Where one statement's quote sits in its transcript line, counted in characters
    from the start of the line's text."""

    statement_id: uuid.UUID
    start: int
    end: int


class SegmentDrawn(BaseModel):
    segment_id: uuid.UUID
    quotes: list[QuoteSpan]
    concepts: list[NodeSummary]


class DrawnOut(BaseModel):
    source_id: uuid.UUID
    statements: int
    concepts: int
    relationships: int
    # Only the lines something was drawn from, in transcript order.
    segments: list[SegmentDrawn]


@router.get("/sources/{source_id}/drawn")
def get_drawn(source_id: uuid.UUID, db: DbDep, graph: GraphDep) -> DrawnOut:
    source = _source(db, source_id)
    rows = db.execute(
        select(Statement, Segment)
        .join(Segment, Segment.id == Statement.segment_id)
        .where(Statement.source_id == source.id)
        .order_by(Segment.idx, Statement.quote_start_char, Statement.id)
    ).all()
    by_segment: dict[uuid.UUID, SegmentDrawn] = {}
    segment_of: dict[uuid.UUID, uuid.UUID] = {}
    for statement, segment in rows:
        drawn = by_segment.setdefault(
            segment.id, SegmentDrawn(segment_id=segment.id, quotes=[], concepts=[])
        )
        # A quote never runs past its line; clamp in case a line was cut again since.
        start = max(0, statement.quote_start_char - segment.start_char)
        end = min(len(segment.text), statement.quote_end_char - segment.start_char)
        if end > start:
            drawn.quotes.append(QuoteSpan(statement_id=statement.id, start=start, end=end))
        segment_of[statement.id] = segment.id

    concepts: set[uuid.UUID] = set()
    relationships: set[uuid.UUID] = set()
    if segment_of:
        links = db.execute(
            select(Evidence.statement_id, Evidence.target_kind, Evidence.target_id)
            .where(Evidence.statement_id.in_(segment_of))
            .order_by(Evidence.id)
        ).all()
        for statement_id, kind, target_id in links:
            if kind == "edge":
                if graph.edge(target_id) is not None:
                    relationships.add(target_id)
                continue
            node = graph.node(target_id)
            # The owner's own point is behind almost every line; it says nothing here.
            if node is None or node.is_self:
                continue
            concepts.add(node.id)
            shown = by_segment[segment_of[statement_id]].concepts
            if all(chip.id != node.id for chip in shown):
                shown.append(summary_of(node))

    return DrawnOut(
        source_id=source.id,
        statements=len(rows),
        concepts=len(concepts),
        relationships=len(relationships),
        segments=list(by_segment.values()),
    )
