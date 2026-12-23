"""Retrieval for one reply (plan v2 section 8.3, v1's mirror chat).

The owner's message is embedded; the nearest statements and concepts are found; each
concept is widened one step through `GraphStore`; and every concept comes with quotes.
What the analysis jobs worked out about those concepts (a pattern, a tension, a blind
spot) comes with them, each with its label (M18-T5), and so do the constellations the
map gathers them into, with the owner's own name and note (D-137).
Reads go through the ORM, so the shared live filter applies: a soft-deleted item can
never be retrieved (rule 19). Nothing here writes.
"""

import datetime
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.analysis import derived
from atlas.companion import topics
from atlas.companion.handles import NODE, Item
from atlas.constellations import store as constellations
from atlas.db.models import Evidence, Node, Statement
from atlas.domain.generated.vocabulary import RecordState
from atlas.graph.store import GraphEdge, GraphNode, GraphStore, load_graph
from atlas.pipeline.matching import cosine
from atlas.providers.base import Embedder

NEAREST_STATEMENTS = 6
NEAREST_NODES = 6
NEIGHBOURS_PER_NODE = 3
QUOTES_PER_NODE = 2
DERIVED_ITEMS = 3
CONSTELLATIONS = 2
# Below this, a neighbour in vector space is not about the message at all.
MIN_SIMILARITY = 0.15


@dataclass(frozen=True)
class Quote:
    statement_id: uuid.UUID
    quote: str
    text: str
    speaker_role: str
    said_at: datetime.datetime
    basis: str | None = None
    stance: str | None = None


@dataclass(frozen=True)
class DerivedFound:
    """A pattern, a tension or a blind spot that rests on a concept found for the
    message. Nobody said it: it carries its label wherever it goes."""

    id: uuid.UUID
    type: str
    name: str
    # `hypothesis` or `observed`, never stated.
    status: str


@dataclass(frozen=True)
class ConstellationFound:
    """A constellation that holds a concept found for the message: how the map gathers
    them, and what the owner calls it and wrote on it. Nobody said the grouping."""

    id: uuid.UUID
    name: str
    # Who the name is from: the owner, a theme the analysis found, or the map itself.
    named_by: str
    note: str | None
    members: tuple[str, ...]


@dataclass
class Retrieved:
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    statements: list[Quote] = field(default_factory=list)
    quotes: dict[uuid.UUID, list[Quote]] = field(default_factory=dict)
    # Names of the nodes an edge joins, for showing it.
    names: dict[uuid.UUID, str] = field(default_factory=dict)
    derived: list[DerivedFound] = field(default_factory=list)
    constellations: list[ConstellationFound] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.nodes or self.statements)


def _nearest[T](vector: list[float], rows: list[tuple[T, list[float]]], limit: int) -> list[T]:
    scored = sorted(((cosine(vector, v), i) for i, (_, v) in enumerate(rows)), reverse=True)
    return [rows[i][0] for score, i in scored[:limit] if score >= MIN_SIMILARITY]


def retrieve(session: Session, embedder: Embedder, message: str) -> Retrieved:
    vector = embedder.embed([message])[0]
    statements = [
        (row, list(row.embedding or []))
        for row in session.scalars(
            select(Statement).where(
                Statement.embedding.is_not(None), Statement.embedding_model == embedder.model
            )
        )
    ]
    node_vectors = [
        (node_id, list(embedding))
        for node_id, embedding in session.execute(
            select(Node.id, Node.embedding).where(
                Node.embedding.is_not(None),
                Node.embedding_model == embedder.model,
                Node.state == RecordState.ACTIVE.value,
            )
        )
    ]
    graph = load_graph(session)
    found = Retrieved()

    near_statements = _nearest(vector, statements, NEAREST_STATEMENTS)
    found.statements = [_quote(row) for row in near_statements]
    # A concept is near when its own text is, or when a near statement is evidence for it.
    node_ids = list(_nearest(vector, node_vectors, NEAREST_NODES))
    if near_statements:
        node_ids += session.scalars(
            select(Evidence.target_id).where(
                Evidence.target_kind == "node",
                Evidence.statement_id.in_([row.id for row in near_statements]),
            )
        ).all()
    seen: set[uuid.UUID] = set()
    for node_id in node_ids:
        node = graph.node(node_id)
        if node is None or node.is_self or node.id in seen:
            continue
        seen.add(node.id)
        found.nodes.append(node)
    found.nodes = found.nodes[: NEAREST_NODES * 2]

    # One step out from each: what it is tied to, and by what.
    edges: dict[uuid.UUID, GraphEdge] = {}
    for node in list(found.nodes):
        neighbours = sorted(graph.neighbours(node.id), key=lambda n: -n.edge.evidence_count)[
            :NEIGHBOURS_PER_NODE
        ]
        for neighbour in neighbours:
            edges[neighbour.edge.id] = neighbour.edge
            for end in (neighbour.edge.from_id, neighbour.edge.to_id):
                other = graph.node(end)
                if other is not None:
                    found.names[other.id] = "you" if other.is_self else other.name
    found.edges = list(edges.values())
    for node in found.nodes:
        found.names[node.id] = node.name
        found.quotes[node.id] = quotes_for(session, node.id)
    found.derived = derived_about(session, graph, [node.id for node in found.nodes])
    found.constellations = constellations_of(session, graph, [node.id for node in found.nodes])
    return found


def derived_about(
    session: Session, graph: GraphStore, node_ids: list[uuid.UUID]
) -> list[DerivedFound]:
    """The derived items that rest on any of these concepts: the ones resting on most
    of them first. One that touches a subject the owner has put off limits is left out
    whole, since its name alone would bring the subject up."""
    near = set(node_ids)
    if not near:
        return []
    ranked = []
    for item in derived.load(session, graph):
        rests_on = {link.to_id for link in item.links}
        if rests_on & near:
            ranked.append((-len(rests_on & near), item.type, str(item.id), item, rests_on))
    ranked.sort(key=lambda row: row[:3])
    everything = {node_id for *_, rests_on in ranked for node_id in rests_on}
    closed = topics.closed_items(session, [Item(NODE, node_id) for node_id in everything])
    return [
        DerivedFound(item.id, item.type, item.name, item.status)
        for *_, item, rests_on in ranked
        if not rests_on & closed
    ][:DERIVED_ITEMS]


def constellations_of(
    session: Session, graph: GraphStore, node_ids: list[uuid.UUID]
) -> list[ConstellationFound]:
    """The constellations that hold any of these concepts: the ones holding most of
    them first. One with a concept in a subject the owner has put off limits is left
    out whole, since its members alone would bring the subject up. Read only."""
    near = set(node_ids)
    if not near:
        return []
    ranked = sorted(
        (
            (-len(near & set(one.member_ids)), str(one.id), one)
            for one in constellations.load(session, graph)
            if near & set(one.member_ids)
        ),
        key=lambda row: row[:2],
    )
    everything = {node_id for *_, one in ranked for node_id in one.member_ids}
    closed = topics.closed_items(session, [Item(NODE, node_id) for node_id in everything])
    found = []
    for *_, one in ranked:
        if closed & set(one.member_ids):
            continue
        names = [node.name for i in one.member_ids if (node := graph.node(i)) is not None]
        by = "owner" if one.owner_name else one.anchor_kind
        found.append(ConstellationFound(one.id, one.name, by, one.note, tuple(names)))
    return found[:CONSTELLATIONS]


def _quote(row: Statement, basis: str | None = None, stance: str | None = None) -> Quote:
    return Quote(row.id, row.quote, row.text, row.speaker_role, row.said_at, basis, stance)


def quotes_for(session: Session, node_id: uuid.UUID, limit: int = QUOTES_PER_NODE) -> list[Quote]:
    rows = session.execute(
        select(Statement, Evidence.basis, Evidence.stance)
        .join(Evidence, Evidence.statement_id == Statement.id)
        .where(Evidence.target_kind == "node", Evidence.target_id == node_id)
        .order_by(Statement.said_at.desc())
        .limit(limit)
    ).all()
    return [_quote(row, basis, stance) for row, basis, stance in rows]
