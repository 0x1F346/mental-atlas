"""Read API for the atlas views beside the map: what the analysis jobs found
(patterns, tensions and blind spots) and the unsorted tray.

Every item here is derived: a job worked it out and nobody stated it. Each carries
its label, and each names the concepts it rests on, which open to their quotes. A
pattern opens to the events it was seen in and the quotes behind them.
"""

import datetime
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from atlas.analysis import derived, tensions
from atlas.api.deps import DbDep
from atlas.api.errors import ApiError
from atlas.api.routes.map import (
    EvidenceItem,
    EvidenceOut,
    NodeSummary,
    quotes_behind,
    summary_of,
)
from atlas.domain import rules
from atlas.domain.generated.vocabulary import NodeType, RelationshipType, Status
from atlas.graph.store import GraphStore, load_graph

router = APIRouter(tags=["atlas"])

HAS_STEP = RelationshipType.HAS_STEP.value
SEEN_IN = RelationshipType.SEEN_IN.value
BETWEEN = RelationshipType.BETWEEN.value
CONCERNS = RelationshipType.CONCERNS.value


def evidence_graph(db: DbDep) -> GraphStore:
    return load_graph(db, with_evidence=True)


GraphDep = Annotated[GraphStore, Depends(evidence_graph)]


class DerivedOut(BaseModel):
    id: uuid.UUID
    name: str
    status: Status
    # Plain-language label. A derived item always carries one.
    status_line: str
    is_hypothesis: bool
    # When a job first found it.
    found_at: datetime.datetime | None


class PatternOut(DerivedOut):
    # First step first.
    steps: list[NodeSummary]
    event_count: int
    source_count: int


class PatternEvent(BaseModel):
    """One event a pattern was seen in, with the quotes that place its steps there."""

    event: NodeSummary
    quotes: list[EvidenceItem]


class PatternDetail(PatternOut):
    events: list[PatternEvent]


class TensionOut(DerivedOut):
    # One side when a single concept has been said both ways.
    sides: list[NodeSummary]
    # The relationship between the two sides whose quotes hold the conflict, if any.
    edge_id: uuid.UUID | None


class BlindSpotOut(DerivedOut):
    concept: NodeSummary
    source_count: int


def _base(item: derived.Item) -> dict[str, object]:
    status = Status(item.status)
    return {
        "id": item.id,
        "name": item.name,
        "status": status,
        "status_line": rules.status_line(status),
        "is_hypothesis": status is Status.HYPOTHESIS,
        "found_at": item.created_at,
    }


def _summaries(graph: GraphStore, ids: list[uuid.UUID]) -> list[NodeSummary]:
    return [summary_of(node) for node_id in ids if (node := graph.node(node_id)) is not None]


def _pattern(graph: GraphStore, item: derived.Item) -> PatternOut:
    events = item.cited(SEEN_IN)
    sources: set[uuid.UUID] = set()
    for event_id in events:
        sources |= _event_sources(graph, item, event_id)
    return PatternOut(
        **_base(item),
        steps=_summaries(graph, item.cited(HAS_STEP)),
        event_count=len(events),
        source_count=len(sources),
    )


def _event_items(graph: GraphStore, item: derived.Item, event_id: uuid.UUID) -> list[uuid.UUID]:
    """The relationships that place the pattern's steps in one event."""
    steps = set(item.cited(HAS_STEP))
    found = []
    for edge in graph.edges():
        occurred = (
            edge.type == RelationshipType.OCCURRED_IN.value
            and edge.to_id == event_id
            and edge.from_id in steps
        )
        led = (
            edge.type == RelationshipType.LED_TO.value
            and edge.context_event_id == event_id
            and edge.from_id in steps
            and edge.to_id in steps
        )
        if occurred or led:
            found.append(edge.id)
    return found


def _event_sources(graph: GraphStore, item: derived.Item, event_id: uuid.UUID) -> set[uuid.UUID]:
    sources = set(graph.sources(event_id))
    for edge_id in _event_items(graph, item, event_id):
        sources |= graph.sources(edge_id)
    return sources


@router.get("/patterns")
def list_patterns(db: DbDep, graph: GraphDep) -> list[PatternOut]:
    """Recurring sequences, each seen in events from two or more sources."""
    found = [_pattern(graph, item) for item in derived.load(db, graph, NodeType.PATTERN.value)]
    return sorted(found, key=lambda p: (-p.source_count, -p.event_count, p.name.casefold()))


def _one(db: Session, graph: GraphStore, kind: NodeType, item_id: uuid.UUID) -> derived.Item:
    for item in derived.load(db, graph, kind.value):
        if item.id == item_id:
            return item
    raise ApiError(404, "not_found", "No such item.")


@router.get("/patterns/{pattern_id}")
def get_pattern(pattern_id: uuid.UUID, db: DbDep, graph: GraphDep) -> PatternDetail:
    """One pattern with the events behind it and their quotes."""
    item = _one(db, graph, NodeType.PATTERN, pattern_id)
    events = []
    for event_id in item.cited(SEEN_IN):
        event = graph.node(event_id)
        if event is None:
            continue
        quotes = {quote.id: quote for quote in quotes_behind(db, "node", event_id)}
        for edge_id in _event_items(graph, item, event_id):
            quotes.update((quote.id, quote) for quote in quotes_behind(db, "edge", edge_id))
        events.append(
            (
                event.first_seen_at,
                PatternEvent(
                    event=summary_of(event),
                    quotes=sorted(quotes.values(), key=lambda q: (q.said_at, str(q.id))),
                ),
            )
        )
    events.sort(key=lambda pair: (pair[0] is None, pair[0], pair[1].event.name))
    return PatternDetail(
        **_pattern(graph, item).model_dump(), events=[event for _, event in events]
    )


def _conflict(graph: GraphStore, sides: list[uuid.UUID]) -> uuid.UUID | None:
    """The relationship between two sides that says they conflict, or that has been
    said both ways."""
    if len(sides) != 2:
        return None
    ends = set(sides)
    between = [
        edge
        for edge in graph.edges()
        if {edge.from_id, edge.to_id} == ends
        and (
            edge.type == RelationshipType.CONFLICTS_WITH.value or tensions.contested(graph, edge.id)
        )
    ]
    between.sort(key=lambda e: (e.type != RelationshipType.CONFLICTS_WITH.value, str(e.id)))
    return between[0].id if between else None


@router.get("/tensions")
def list_tensions(db: DbDep, graph: GraphDep) -> list[TensionOut]:
    """Things that pull against each other, or one thing said both ways."""
    found = []
    for item in derived.load(db, graph, NodeType.TENSION.value):
        sides = item.cited(BETWEEN)
        found.append(
            TensionOut(
                **_base(item),
                sides=sorted(_summaries(graph, sides), key=lambda s: s.name.casefold()),
                edge_id=_conflict(graph, sides),
            )
        )
    return sorted(found, key=lambda t: t.name.casefold())


@router.get("/blind-spots")
def list_blind_spots(db: DbDep, graph: GraphDep) -> list[BlindSpotOut]:
    """What has come up in two or more sources and the owner has not said themselves.
    Each is an observation or a hypothesis, never more."""
    found = []
    for item in derived.load(db, graph, NodeType.BLIND_SPOT.value):
        concept = graph.node(item.cited(CONCERNS)[0])
        if concept is None:
            continue
        found.append(
            BlindSpotOut(
                **_base(item),
                concept=summary_of(concept),
                source_count=len(graph.sources(concept.id)),
            )
        )
    return sorted(found, key=lambda b: (-b.source_count, b.name.casefold()))


# --- The unsorted tray ---------------------------------------------------------


class UnsortedItem(BaseModel):
    """Something said that fitted no type. Kept off the map."""

    id: uuid.UUID
    name: str
    description: str | None
    # Why it fitted nothing, in the extraction's own words. May be empty.
    reason: str
    evidence_count: int
    source_count: int
    first_seen_at: datetime.datetime | None
    last_seen_at: datetime.datetime | None


class UnsortedGroup(BaseModel):
    # The type the extraction would have liked, as it worded it. Empty when it named none.
    suggested_type: str
    # Set when that is a type the vocabulary already has: the item failed a check, and
    # the vocabulary lacks nothing.
    known_type: NodeType | None
    items: list[UnsortedItem]


def unsorted_graph(db: DbDep) -> GraphStore:
    return load_graph(db, include_unsorted=True, with_evidence=True)


UnsortedDep = Annotated[GraphStore, Depends(unsorted_graph)]


def _known(suggested: str) -> NodeType | None:
    key = suggested.casefold().replace(" ", "_")
    return next((t for t in NodeType if t.value == key and t is not NodeType.UNSORTED), None)


@router.get("/unsorted")
def list_unsorted(graph: UnsortedDep) -> list[UnsortedGroup]:
    """Misfits grouped by the type suggested for them, the largest group first, so
    the owner can see what the vocabulary lacks."""
    groups: dict[str, tuple[str, list[UnsortedItem]]] = {}
    for node in graph.nodes():
        if node.type != NodeType.UNSORTED.value:
            continue
        suggested = " ".join(str(node.attributes.get("suggested_type") or "").split())
        _, items = groups.setdefault(suggested.casefold(), (suggested, []))
        items.append(
            UnsortedItem(
                id=node.id,
                name=node.name,
                description=node.description,
                reason=str(node.attributes.get("reason") or ""),
                evidence_count=node.evidence_count,
                source_count=len(graph.sources(node.id)),
                first_seen_at=node.first_seen_at,
                last_seen_at=node.last_seen_at,
            )
        )
    found = [
        UnsortedGroup(
            suggested_type=suggested,
            known_type=_known(suggested),
            items=sorted(items, key=lambda item: item.name.casefold()),
        )
        for suggested, items in groups.values()
    ]
    return sorted(found, key=lambda g: (not g.suggested_type, -len(g.items), g.suggested_type))


@router.get("/unsorted/{node_id}/evidence")
def unsorted_evidence(node_id: uuid.UUID, db: DbDep, graph: UnsortedDep) -> EvidenceOut:
    """The quotes behind an unsorted item."""
    node = graph.node(node_id)
    if node is None or node.type != NodeType.UNSORTED.value:
        raise ApiError(404, "not_found", "No such item.")
    status = Status(node.status)
    return EvidenceOut(
        target_kind="node",
        target_id=node.id,
        title=node.name,
        status=status,
        status_line=rules.status_line(status),
        is_hypothesis=status is Status.HYPOTHESIS,
        items=quotes_behind(db, "node", node.id),
    )
