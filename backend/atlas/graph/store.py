"""GraphStore: the one interface every graph read goes through.

V1 has a single implementation, an in-memory copy of one user's graph loaded from
Postgres. One user's graph is small, so algorithms run on this copy. A second
implementation (for example a read-only Neo4j copy) can be added behind the same
interface without touching callers.
"""

import datetime
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import Edge, Evidence, LifeArea, Node, NodeAlias, Statement
from atlas.db.seed import SELF_NODE_NAME
from atlas.domain import people
from atlas.domain.generated.vocabulary import CORE_TYPES, NodeType, RecordState

Direction = Literal["out", "in"]


@dataclass(frozen=True)
class GraphNode:
    id: uuid.UUID
    type: str
    kind: str | None
    name: str
    normalized_name: str
    description: str | None
    attributes: dict[str, Any]
    status: str
    noticed_by: tuple[str, ...]
    evidence_count: int
    first_seen_at: datetime.datetime | None
    last_seen_at: datetime.datetime | None
    life_area: str | None
    life_area_weights: dict[str, float]
    is_system: bool
    also_in: tuple[str, ...] = ()
    # Set by the owner. `atlas.graph.chapters` says which chapters it is in.
    chapters: tuple[str, ...] = ()
    # Who a person is to the owner: "Sam's girlfriend" (D-166).
    who: str | None = None

    @property
    def is_self(self) -> bool:
        return bool(self.attributes.get("is_self"))


@dataclass(frozen=True)
class GraphEdge:
    id: uuid.UUID
    type: str
    from_id: uuid.UUID
    to_id: uuid.UUID
    context_event_id: uuid.UUID | None
    attributes: dict[str, Any]
    status: str
    noticed_by: tuple[str, ...]
    evidence_count: int
    first_seen_at: datetime.datetime | None
    last_seen_at: datetime.datetime | None
    valid_from: datetime.date | None
    valid_to: datetime.date | None


@dataclass(frozen=True)
class GraphEvidence:
    """One live link from a statement to a concept or a relationship: where it was said,
    by whom and how. Never the words."""

    statement_id: uuid.UUID
    source_id: uuid.UUID
    stance: str
    basis: str
    speaker_role: str
    said_at: datetime.datetime


@dataclass(frozen=True)
class Neighbour:
    edge: GraphEdge
    node: GraphNode
    direction: Direction  # "out": the edge runs from the asked-about node to this one.


@dataclass(frozen=True)
class Connections:
    """What lies between two nodes: every node and edge on a short path from one to the other."""

    nodes: tuple[GraphNode, ...]  # The nodes in between, nearest to the first end first.
    edges: tuple[GraphEdge, ...]
    # True when the search stopped at its limit, so more paths exist than are shown.
    truncated: bool = False


MAX_HOPS = 3
MAX_PATHS = 200


class GraphStore(Protocol):
    def nodes(self) -> Sequence[GraphNode]: ...
    def node(self, node_id: uuid.UUID) -> GraphNode | None: ...
    def edges(self) -> Sequence[GraphEdge]: ...
    def edge(self, edge_id: uuid.UUID) -> GraphEdge | None: ...
    def neighbours(self, node_id: uuid.UUID) -> Sequence[Neighbour]: ...
    def connections(
        self, first: uuid.UUID, second: uuid.UUID, max_hops: int = MAX_HOPS
    ) -> Connections: ...
    def evidence(self, item_id: uuid.UUID) -> Sequence[GraphEvidence]: ...
    def sources(self, item_id: uuid.UUID) -> frozenset[uuid.UUID]: ...


class InMemoryGraphStore:
    """One user's active graph, held in memory."""

    def __init__(
        self,
        nodes: Sequence[GraphNode],
        edges: Sequence[GraphEdge],
        evidence: dict[uuid.UUID, list[GraphEvidence]] | None = None,
    ) -> None:
        # The live evidence behind each concept and relationship, when it was asked for.
        self._evidence = evidence or {}
        self._nodes = {node.id: node for node in nodes}
        # An edge is only part of the graph when both of its ends are.
        self._edges = {
            edge.id: edge
            for edge in edges
            if edge.from_id in self._nodes and edge.to_id in self._nodes
        }
        self._adjacent: dict[uuid.UUID, list[Neighbour]] = defaultdict(list)
        for edge in self._edges.values():
            self._adjacent[edge.from_id].append(Neighbour(edge, self._nodes[edge.to_id], "out"))
            self._adjacent[edge.to_id].append(Neighbour(edge, self._nodes[edge.from_id], "in"))

    def nodes(self) -> Sequence[GraphNode]:
        return list(self._nodes.values())

    def node(self, node_id: uuid.UUID) -> GraphNode | None:
        return self._nodes.get(node_id)

    def edges(self) -> Sequence[GraphEdge]:
        return list(self._edges.values())

    def edge(self, edge_id: uuid.UUID) -> GraphEdge | None:
        return self._edges.get(edge_id)

    def neighbours(self, node_id: uuid.UUID) -> Sequence[Neighbour]:
        return sorted(self._adjacent.get(node_id, []), key=lambda n: (n.edge.type, n.node.name))

    def evidence(self, item_id: uuid.UUID) -> Sequence[GraphEvidence]:
        """The live evidence behind a concept or a relationship, oldest first. Empty
        unless the graph was loaded with its evidence."""
        return self._evidence.get(item_id, [])

    def sources(self, item_id: uuid.UUID) -> frozenset[uuid.UUID]:
        """The sources a concept or a relationship has live evidence in."""
        return frozenset(e.source_id for e in self.evidence(item_id))

    def connections(
        self, first: uuid.UUID, second: uuid.UUID, max_hops: int = MAX_HOPS
    ) -> Connections:
        """Every simple path of at most `max_hops` relationships between two nodes.

        Relationships are followed in either direction. The owner's own node is never
        a step on the way: nearly everything hangs from it, so a path through it says
        nothing about how the two ends relate.
        """
        if first == second or first not in self._nodes or second not in self._nodes:
            return Connections((), ())
        depth: dict[uuid.UUID, int] = {}
        edges: dict[uuid.UUID, GraphEdge] = {}
        found = 0
        truncated = False
        # (node, nodes on the path so far, edges on the path so far)
        stack: list[tuple[uuid.UUID, tuple[uuid.UUID, ...], tuple[GraphEdge, ...]]] = [
            (first, (first,), ())
        ]
        while stack:
            current, path, used = stack.pop()
            for neighbour in self.neighbours(current):
                step = neighbour.node.id
                if step in path:
                    continue
                if step == second:
                    if found >= MAX_PATHS:
                        truncated = True
                        continue
                    found += 1
                    for edge in (*used, neighbour.edge):
                        edges[edge.id] = edge
                    for hops, node_id in enumerate(path[1:], start=1):
                        depth[node_id] = min(depth.get(node_id, hops), hops)
                elif len(used) + 1 < max_hops and not neighbour.node.is_self:
                    stack.append((step, (*path, step), (*used, neighbour.edge)))
        between = sorted(depth, key=lambda node_id: (depth[node_id], self._nodes[node_id].name))
        return Connections(
            nodes=tuple(self._nodes[node_id] for node_id in between),
            edges=tuple(sorted(edges.values(), key=lambda edge: (edge.type, str(edge.id)))),
            truncated=truncated,
        )


def owner_name(session: Session) -> str | None:
    """What the owner is called, once they have said it: the name on their own rune."""
    name = session.scalar(
        select(Node.name).where(
            Node.type == NodeType.PERSON.value, Node.attributes["is_self"].as_boolean().is_(True)
        )
    )
    return None if name is None or name == SELF_NODE_NAME else name


def _names_of_people(session: Session) -> dict[uuid.UUID, list[str]]:
    """Every other name of each person, the first heard first."""
    names: dict[uuid.UUID, list[str]] = defaultdict(list)
    for node_id, alias in session.execute(
        select(NodeAlias.node_id, NodeAlias.alias)
        .join(Node, Node.id == NodeAlias.node_id)
        .where(Node.type == NodeType.PERSON.value)
        .order_by(NodeAlias.id)
    ):
        names[node_id].append(alias)
    return names


def shown_name(node: Node, others: Sequence[str]) -> str:
    """A person by their own name when it is known. A name the owner chose always stands."""
    if (
        node.type != NodeType.PERSON.value
        or "name" in node.owner_set
        or node.attributes.get("is_self")
    ):
        return node.name
    return people.own_name(node.name, others, _relationship(node))


def name_on_atlas(session: Session, node: Node) -> str:
    """The name one concept goes by, for whoever has its row and not the graph."""
    if node.type != NodeType.PERSON.value:
        return node.name
    others = session.scalars(
        select(NodeAlias.alias).where(NodeAlias.node_id == node.id).order_by(NodeAlias.id)
    ).all()
    return shown_name(node, others)


def _relationship(node: Node) -> str | None:
    said = node.attributes.get("relationship_to_owner")
    return said if isinstance(said, str) else None


def _described(node: Node, owner: str | None) -> str | None:
    """What is said about it, by the owner's name and without what has passed since."""
    said = node.description or ""
    if node.type == NodeType.PERSON.value:
        said = people.lasting(said)
    return people.with_owner(said, owner) or None


def _who(node: Node, owner: str | None, others: Sequence[str]) -> str | None:
    if node.type != NodeType.PERSON.value or node.attributes.get("is_self"):
        return None
    return people.who_line(owner, node.name, _relationship(node), others)


def load_graph(
    session: Session, *, include_unsorted: bool = False, with_evidence: bool = False
) -> InMemoryGraphStore:
    """Read the current user's active graph from Postgres, the only source of truth.

    `with_evidence` also reads where each concept and relationship was said (the
    analysis jobs ask for it). Like every read here it goes through the live-rows
    filter, so nothing soft-deleted is in it.
    """
    types = [t.value for t in CORE_TYPES]
    if include_unsorted:
        types.append(NodeType.UNSORTED.value)
    areas = {area.id: area.key for area in session.scalars(select(LifeArea))}
    owner = owner_name(session)
    called = _names_of_people(session)
    nodes = [
        GraphNode(
            id=n.id,
            type=n.type,
            kind=n.kind,
            name=shown_name(n, called.get(n.id, ())),
            normalized_name=n.normalized_name,
            description=_described(n, owner),
            attributes=dict(n.attributes),
            status=n.status,
            noticed_by=tuple(n.noticed_by),
            evidence_count=n.evidence_count,
            first_seen_at=n.first_seen_at,
            last_seen_at=n.last_seen_at,
            life_area=areas.get(n.life_area_id) if n.life_area_id else None,
            life_area_weights=dict(n.life_area_weights),
            is_system=n.is_system,
            also_in=tuple(n.also_in),
            chapters=tuple(n.chapters),
            who=_who(n, owner, called.get(n.id, ())),
        )
        for n in session.scalars(
            select(Node)
            .where(Node.state == RecordState.ACTIVE.value, Node.type.in_(types))
            .order_by(Node.id)
        )
    ]
    edges = [
        GraphEdge(
            id=e.id,
            type=e.type,
            from_id=e.from_node_id,
            to_id=e.to_node_id,
            context_event_id=e.context_event_id,
            attributes=dict(e.attributes),
            status=e.status,
            noticed_by=tuple(e.noticed_by),
            evidence_count=e.evidence_count,
            first_seen_at=e.first_seen_at,
            last_seen_at=e.last_seen_at,
            valid_from=e.valid_from,
            valid_to=e.valid_to,
        )
        for e in session.scalars(
            select(Edge).where(Edge.state == RecordState.ACTIVE.value).order_by(Edge.id)
        )
    ]
    evidence: dict[uuid.UUID, list[GraphEvidence]] = defaultdict(list)
    if with_evidence:
        for row in session.execute(
            select(
                Evidence.target_id,
                Evidence.statement_id,
                Statement.source_id,
                Evidence.stance,
                Evidence.basis,
                Statement.speaker_role,
                Statement.said_at,
            )
            .join(Statement, Statement.id == Evidence.statement_id)
            .order_by(Statement.said_at, Evidence.id)
        ):
            evidence[row[0]].append(GraphEvidence(*row[1:]))
    return InMemoryGraphStore(nodes, edges, dict(evidence))
