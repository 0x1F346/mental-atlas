"""Retrieval for one reply (plan v2 section 8.3, v1's mirror chat).

The owner's message is embedded; the nearest statements and concepts are found; each
concept is widened one step through `GraphStore`; and every concept comes with quotes.
What the analysis jobs worked out about those concepts (a pattern, a tension, a blind
spot) comes with them, each with its label (M18-T5), and so do the constellations the
map gathers them into, with the owner's own name and note (D-137).
When the owner asks about something from its card in the atlas, that comes first (D-149).
Reads go through the ORM, so the shared live filter applies: a soft-deleted item can
never be retrieved (rule 19). Nothing here writes.
"""

import datetime
import textwrap
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.analysis import derived
from atlas.companion import topics
from atlas.companion.handles import DERIVED, EDGE, NODE, STATEMENT, Item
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
# As much of a quote as is needed to say which one the owner is asking about.
QUOTE_NAME_CHARS = 160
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


@dataclass(frozen=True)
class Subject:
    """What the owner asked about from its card: a concept, a relationship, a
    constellation, a derived item or a quote, by its id."""

    kind: str
    id: uuid.UUID


@dataclass(frozen=True)
class Opened:
    """A subject as the live atlas holds it, with the concepts it rests on."""

    name: str
    node_ids: tuple[uuid.UUID, ...]
    edge: GraphEdge | None = None
    derived: DerivedFound | None = None
    constellation: ConstellationFound | None = None
    quote: Quote | None = None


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
    # The name of what the owner asked about from its card, and which kind of thing it is.
    # It is the first of its kind.
    subject: str | None = None
    subject_kind: str | None = None

    @property
    def empty(self) -> bool:
        return not (self.nodes or self.statements)


def _nearest[T](vector: list[float], rows: list[tuple[T, list[float]]], limit: int) -> list[T]:
    scored = sorted(((cosine(vector, v), i) for i, (_, v) in enumerate(rows)), reverse=True)
    return [rows[i][0] for score, i in scored[:limit] if score >= MIN_SIMILARITY]


def retrieve(
    session: Session, embedder: Embedder, message: str, about: Subject | None = None
) -> Retrieved:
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
        if embedding is not None
    ]
    graph = load_graph(session)
    opened = open_subject(session, graph, about) if about is not None else None
    found = Retrieved()
    if about is not None and opened is not None:
        found.subject, found.subject_kind = opened.name, about.kind

    near_statements = _nearest(vector, statements, NEAREST_STATEMENTS)
    found.statements = [_quote(row) for row in near_statements]
    if opened and opened.edge:
        said = quotes_for(session, opened.edge.id, EDGE)
        found.statements = list(
            {quote.statement_id: quote for quote in [*said, *found.statements]}.values()
        )
    if opened and opened.quote:
        rest = [one for one in found.statements if one.statement_id != opened.quote.statement_id]
        found.statements = [opened.quote, *rest]
    # A concept is near when its own text is, or when a near statement is evidence for it.
    node_ids = list(opened.node_ids) if opened else []
    node_ids += _nearest(vector, node_vectors, NEAREST_NODES)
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
    if opened and opened.edge:
        edges[opened.edge.id] = opened.edge
        for end in (opened.edge.from_id, opened.edge.to_id):
            found.names[end] = _name(graph, end)
    for node in list(found.nodes):
        neighbours = sorted(graph.neighbours(node.id), key=lambda n: -n.edge.evidence_count)[
            :NEIGHBOURS_PER_NODE
        ]
        for neighbour in neighbours:
            edges[neighbour.edge.id] = neighbour.edge
            for end in (neighbour.edge.from_id, neighbour.edge.to_id):
                found.names[end] = _name(graph, end)
    found.edges = list(edges.values())
    for node in found.nodes:
        found.names[node.id] = node.name
        found.quotes[node.id] = quotes_for(session, node.id)
    near = [node.id for node in found.nodes]
    found.derived = derived_about(session, graph, near)
    found.constellations = constellations_of(session, graph, near)
    if opened and opened.derived:
        found.derived = _first(opened.derived, found.derived)
    if opened and opened.constellation:
        found.constellations = _first(opened.constellation, found.constellations)
    return found


def _name(graph: GraphStore, node_id: uuid.UUID) -> str:
    node = graph.node(node_id)
    assert node is not None  # The ends of a live relationship are live.
    return "you" if node.is_self else node.name


def _first[T: (DerivedFound, ConstellationFound)](one: T, others: list[T]) -> list[T]:
    rest = [other for other in others if other.id != one.id]
    rest.insert(0, one)
    return rest


def open_subject(session: Session, graph: GraphStore, about: Subject) -> Opened | None:
    """What the owner asked about, or None when it is not in the live atlas. A subject
    they have put off limits is given all the same: they raised it themselves."""
    if about.kind == NODE:
        node = graph.node(about.id)
        return Opened(node.name, (node.id,)) if node is not None and not node.is_self else None
    if about.kind == EDGE:
        edge = graph.edge(about.id)
        if edge is None:
            return None
        ends = (edge.from_id, edge.to_id)
        name = f"{_name(graph, edge.from_id)} {edge.type} {_name(graph, edge.to_id)}"
        return Opened(name, ends, edge=edge)
    if about.kind == DERIVED:
        item = next((one for one in derived.load(session, graph) if one.id == about.id), None)
        if item is None:
            return None
        rests_on = tuple(dict.fromkeys(link.to_id for link in item.links))
        return Opened(item.name, rests_on[:NEAREST_NODES], derived=_derived(item))
    if about.kind == STATEMENT:
        said = session.scalars(select(Statement).where(Statement.id == about.id)).first()
        if said is None:
            return None
        speaks_of = session.scalars(
            select(Evidence.target_id)
            .where(Evidence.target_kind == NODE, Evidence.statement_id == said.id)
            .order_by(Evidence.id)
            .limit(NEAREST_NODES)
        ).all()
        name = textwrap.shorten(said.quote, QUOTE_NAME_CHARS, placeholder="…")
        return Opened(name, tuple(speaks_of), quote=_quote(said))
    group = next((one for one in constellations.load(session, graph) if one.id == about.id), None)
    if group is None:
        return None
    members = [node for i in group.member_ids if (node := graph.node(i)) is not None]
    members.sort(key=lambda node: -node.evidence_count)
    return Opened(
        group.name,
        tuple(node.id for node in members[:NEAREST_NODES]),
        constellation=_constellation(graph, group),
    )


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
    return [_derived(item) for *_, item, rests_on in ranked if not rests_on & closed][
        :DERIVED_ITEMS
    ]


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
    return [_constellation(graph, one) for *_, one in ranked if not closed & set(one.member_ids)][
        :CONSTELLATIONS
    ]


def _derived(item: derived.Item) -> DerivedFound:
    return DerivedFound(item.id, item.type, item.name, item.status)


def _constellation(graph: GraphStore, one: constellations.Constellation) -> ConstellationFound:
    names = [node.name for i in one.member_ids if (node := graph.node(i)) is not None]
    by = "owner" if one.owner_name else one.anchor_kind
    return ConstellationFound(one.id, one.name, by, one.note, tuple(names))


def _quote(row: Statement, basis: str | None = None, stance: str | None = None) -> Quote:
    return Quote(row.id, row.quote, row.text, row.speaker_role, row.said_at, basis, stance)


def quotes_for(
    session: Session, target_id: uuid.UUID, kind: str = NODE, limit: int = QUOTES_PER_NODE
) -> list[Quote]:
    rows = session.execute(
        select(Statement, Evidence.basis, Evidence.stance)
        .join(Evidence, Evidence.statement_id == Statement.id)
        .where(Evidence.target_kind == kind, Evidence.target_id == target_id)
        .order_by(Statement.said_at.desc())
        .limit(limit)
    ).all()
    return [_quote(row, basis, stance) for row, basis, stance in rows]
