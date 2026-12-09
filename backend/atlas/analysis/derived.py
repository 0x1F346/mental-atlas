"""Derived items: the patterns, tensions and blind spots the analysis jobs write.

Each is a row of `nodes` with a derived type, and what it cites are rows of `edges`
from it to the concepts it rests on (`HAS_STEP`, `SEEN_IN`, `BETWEEN`, `CONCERNS`).
This module is the only writer and the only reader of those rows; everything else
reads `nodes` and `edges` without them (atlas.db.live).

Rules held here for every job:

- Nothing is stored without citations: an item that cites nothing is refused.
- An item is a hypothesis or an observation, never stated: nobody said it, a job
  worked it out. It is an observation only when what it rests on is one.
- A job's run replaces the run before. An item that rests on the same things as an
  earlier one keeps that one's id, so what pointed at it still does.
- An item is shown only while everything it cites is in the live graph. A concept
  the owner deleted takes the items that cite it out of every read at once, before
  the job has run again.
"""

import datetime
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from atlas.analysis.base import AnalysisContext
from atlas.db.ids import new_id
from atlas.db.live import DERIVED_EDGE_TYPES, with_derived
from atlas.db.models import Edge, Node
from atlas.domain.generated.vocabulary import (
    DERIVED_TYPES,
    ENDPOINTS,
    VOCABULARY_VERSION,
    NodeType,
    NoticedBy,
    RecordState,
    RelationshipType,
    Status,
)
from atlas.domain.text import normalize_name
from atlas.graph.store import GraphStore

MAX_NAME = 200
ALLOWED_STATUS = frozenset({Status.HYPOTHESIS.value, Status.OBSERVED.value})


@dataclass(frozen=True)
class Link:
    """One citation: a link from a derived item to a concept it rests on."""

    type: str
    to_id: uuid.UUID
    order: int | None = None


@dataclass(frozen=True)
class Draft:
    name: str
    links: tuple[Link, ...]
    status: str = Status.HYPOTHESIS.value
    description: str | None = None


@dataclass(frozen=True)
class Item:
    """A stored derived item, as a reader gets it."""

    id: uuid.UUID
    type: str
    name: str
    status: str
    description: str | None
    links: tuple[Link, ...]
    run_id: uuid.UUID | None
    created_at: datetime.datetime | None = field(default=None, compare=False)

    def cited(self, link_type: str) -> list[uuid.UUID]:
        """The concepts cited by one kind of link, in order where the link has one."""
        found = [link for link in self.links if link.type == link_type]
        return [link.to_id for link in sorted(found, key=_by_order)]


type Key = tuple[tuple[str, int, str], ...]


def _by_order(link: Link) -> tuple[str, int, str]:
    return (link.type, link.order or 0, str(link.to_id))


def identity(links: Sequence[Link], types: frozenset[str]) -> Key:
    """What makes an item the same item from one run to the next: the links of the
    kinds that say what it is, and not the ones that only say where it was seen."""
    return tuple(
        sorted(
            (link.type, link.order or 0, str(link.to_id)) for link in links if link.type in types
        )
    )


def _stored(session: Session, node_type: str | None = None) -> list[Item]:
    wanted = [node_type] if node_type else sorted(t.value for t in DERIVED_TYPES)
    rows = session.execute(
        with_derived(
            select(
                Node.id, Node.type, Node.name, Node.status, Node.description, Node.run_id,
                Node.created_at,
            ).where(Node.type.in_(wanted), Node.state == RecordState.ACTIVE.value)
        ).order_by(Node.id)
    ).all()  # fmt: skip
    links: dict[uuid.UUID, list[Link]] = defaultdict(list)
    if rows:
        for from_id, edge_type, to_id, attributes in session.execute(
            with_derived(
                select(Edge.from_node_id, Edge.type, Edge.to_node_id, Edge.attributes)
                .where(
                    Edge.from_node_id.in_([row.id for row in rows]),
                    Edge.type.in_(DERIVED_EDGE_TYPES),
                )
                .order_by(Edge.id)
            )
        ):
            order = attributes.get("order") if isinstance(attributes, dict) else None
            links[from_id].append(Link(edge_type, to_id, int(order) if order else None))
    return [
        Item(
            row.id,
            row.type,
            row.name,
            row.status,
            row.description,
            tuple(sorted(links[row.id], key=_by_order)),
            row.run_id,
            row.created_at,
        )
        for row in rows
    ]


def stored(session: Session, node_type: str | None = None) -> list[Item]:
    """Every derived item as it is stored, whether or not it still holds. For the
    scorecard and for counting; a reader that shows items uses `load`."""
    return _stored(session, node_type)


def load(session: Session, graph: GraphStore, node_type: str | None = None) -> list[Item]:
    """The derived items that still hold: every concept each one cites is in the live
    graph. One the owner's deletion has undercut is left out, whole (rule 19)."""
    return [
        item
        for item in _stored(session, node_type)
        if item.links and all(graph.node(link.to_id) is not None for link in item.links)
    ]


def holding(session: Session, graph: GraphStore, ids: Iterable[uuid.UUID]) -> bool:
    """Whether every one of these derived items is stored and still holds."""
    wanted = set(ids)
    return wanted <= {item.id for item in load(session, graph)} if wanted else True


def replace(
    ctx: AnalysisContext, node_type: NodeType, drafts: Sequence[Draft], same_by: frozenset[str]
) -> dict[str, int]:
    """Write this run's items of one type in place of the run before's.

    `same_by` names the kinds of link that make an item the same item as an earlier
    one, which then keeps its id and the time it was first found.
    """
    assert node_type in DERIVED_TYPES
    session = ctx.session
    earlier: dict[Key, Item] = {}
    for item in _stored(session, node_type.value):
        earlier.setdefault(identity(item.links, same_by), item)

    wanted: dict[Key, Draft] = {}
    for draft in drafts:
        _check(ctx.graph, node_type, draft)
        wanted.setdefault(identity(draft.links, same_by), draft)

    # Removed with their links, which hang from them.
    session.execute(delete(Node).where(Node.type == node_type.value))
    session.flush()

    kept = 0
    for key, draft in wanted.items():
        before = earlier.get(key)
        kept += before is not None
        node = Node(
            id=before.id if before else new_id(),
            user_id=ctx.user_id,
            type=node_type.value,
            name=draft.name[:MAX_NAME],
            normalized_name=normalize_name(draft.name[:MAX_NAME]),
            description=draft.description,
            status=draft.status,
            noticed_by=[NoticedBy.AI.value],
            state=RecordState.ACTIVE.value,
            schema_version=VOCABULARY_VERSION,
            run_id=ctx.run.id,
        )
        if before is not None and before.created_at is not None:
            node.created_at = before.created_at
        session.add(node)
        session.flush()
        seen: set[tuple[str, uuid.UUID]] = set()
        for link in draft.links:
            if (link.type, link.to_id) in seen:
                continue
            seen.add((link.type, link.to_id))
            attributes: dict[str, Any] = {"order": link.order} if link.order is not None else {}
            session.add(
                Edge(
                    user_id=ctx.user_id,
                    type=link.type,
                    from_node_id=node.id,
                    to_node_id=link.to_id,
                    attributes=attributes,
                    status=draft.status,
                    noticed_by=[NoticedBy.AI.value],
                    state=RecordState.ACTIVE.value,
                    run_id=ctx.run.id,
                )
            )
    session.flush()
    return {
        "written": len(wanted),
        "kept": kept,
        "new": len(wanted) - kept,
        "removed": len(set(earlier) - set(wanted)),
    }


def _check(graph: GraphStore, node_type: NodeType, draft: Draft) -> None:
    """Refuse an item that cites nothing, cites what is not in the live graph, claims
    to have been stated, or links in a way the vocabulary does not allow."""
    if not draft.links:
        raise ValueError("a derived item must cite what it rests on")
    if draft.status not in ALLOWED_STATUS:
        raise ValueError("a derived item is a hypothesis or an observation")
    if not draft.name.strip():
        raise ValueError("a derived item needs a name")
    for link in draft.links:
        allowed_from, allowed_to = ENDPOINTS[RelationshipType(link.type)]
        target = graph.node(link.to_id)
        if target is None:
            raise ValueError("a derived item may only cite what is in the live graph")
        if node_type not in allowed_from or NodeType(target.type) not in allowed_to:
            raise ValueError("a link the vocabulary does not allow")
