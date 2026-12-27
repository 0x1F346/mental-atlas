"""The owner's edits after commit: edit, soft-delete, restore, merge and split.

Run by the worker, the only writer to the atlas, each in one transaction: check the
request, apply it, log it with before and after values (rule 20), and recompute
everything it touched with the commit-time rules. A refusal raises `EditRefused`,
which rolls the whole action back.

Deleting is soft and reversible: rows keep `deleted_at`, and a restore brings back
exactly what that delete took with it. Edits and deletes are re-applied by
fingerprint when a reprocess recreates the item they were made on (`reapply`).
"""

import datetime
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db import atlas_store
from atlas.db.ids import new_id
from atlas.db.live import all_rows
from atlas.db.models import (
    Edge,
    Evidence,
    ItemEdit,
    LifeArea,
    Node,
    NodeAlias,
    Run,
    Statement,
)
from atlas.domain.chapters import Chapter, in_order
from atlas.domain.generated.vocabulary import (
    VOCABULARY_VERSION,
    EvidenceBasis,
    EvidenceStance,
    RecordState,
    SpeakerRole,
)
from atlas.domain.rules import EvidenceFact, RuleViolation
from atlas.domain.text import normalize_name
from atlas.graph.chapters import placed
from atlas.graph.store import name_on_atlas
from atlas.providers.base import Embedder
from atlas.review.fingerprints import (
    edge_fingerprint,
    evidence_fingerprint,
    node_fingerprint,
    statement_fingerprint,
)
from atlas.review.items import Reason
from atlas.review.validate import (
    EdgeEnd,
    EditRefused,
    clean_edge_edit,
    clean_node_edit,
    clean_statement_edit,
)


class Action(StrEnum):
    EDIT = "edit"
    DELETE = "delete"
    RESTORE = "restore"
    MERGE = "merge"
    SPLIT = "split"


class Target(StrEnum):
    NODE = "node"
    EDGE = "edge"
    STATEMENT = "statement"
    EVIDENCE = "evidence"


MODELS: dict[Target, type[Node | Edge | Statement | Evidence]] = {
    Target.NODE: Node,
    Target.EDGE: Edge,
    Target.STATEMENT: Statement,
    Target.EVIDENCE: Evidence,
}
PURGE = "purge"  # The item job that removes every soft-deleted row for good.
REAPPLIED = "_reapplied"  # Marks a log row written when an edit was re-applied after a reprocess.
# Marks a log row for a change the pipeline proposed and the owner approved in review; its
# value is the run that proposed it (D-147).
PROPOSED = "_proposed_by"


@dataclass
class Request:
    """One item job, as the API queues it."""

    action: Action
    kind: Target
    id: uuid.UUID
    changes: dict[str, Any] = field(default_factory=dict)
    reason: Reason | None = None
    confirm: bool = False
    into: uuid.UUID | None = None  # Merge: the concept this one is folded into.
    statement_ids: list[uuid.UUID] = field(default_factory=list)  # Split: quotes that move.
    proposed_by: uuid.UUID | None = None  # The run that proposed it, when the owner did not.

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "Request":
        return cls(
            action=Action(payload["action"]),
            kind=Target(payload["kind"]),
            id=uuid.UUID(payload["id"]),
            changes=payload.get("changes") or {},
            reason=Reason(payload["reason"]) if payload.get("reason") else None,
            confirm=bool(payload.get("confirm")),
            into=uuid.UUID(payload["into"]) if payload.get("into") else None,
            statement_ids=[uuid.UUID(s) for s in payload.get("statement_ids", [])],
        )

    def payload(self) -> dict[str, Any]:
        return {
            "action": self.action.value,
            "kind": self.kind.value,
            "id": str(self.id),
            "changes": self.changes,
            "reason": self.reason.value if self.reason else None,
            "confirm": self.confirm,
            "into": str(self.into) if self.into else None,
            "statement_ids": [str(s) for s in self.statement_ids],
        }


@dataclass
class Touched:
    nodes: set[uuid.UUID] = field(default_factory=set)
    edges: set[uuid.UUID] = field(default_factory=set)
    embed_nodes: set[uuid.UUID] = field(default_factory=set)
    embed_statements: set[uuid.UUID] = field(default_factory=set)


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


# --- Reading rows, deleted ones included --------------------------------------


def get_any(session: Session, kind: Target, row_id: uuid.UUID) -> Any:
    model = MODELS[kind]
    return session.scalars(all_rows(select(model).where(model.id == row_id))).one_or_none()


def get_live(session: Session, kind: Target, row_id: uuid.UUID) -> Any:
    row = get_any(session, kind, row_id)
    if row is None:
        raise EditRefused("item_not_found", "No such item.")
    if row.deleted_at is not None:
        raise EditRefused("item_deleted", "This item is deleted. Restore it first.")
    return row


# --- Snapshots and fingerprints ------------------------------------------------


def _iso(value: object) -> str | None:
    return value.isoformat() if isinstance(value, datetime.date) else None


def snapshot(session: Session, kind: Target, row: Any) -> dict[str, Any]:
    """The owner-editable values of a row. Content: stored, never logged."""
    if kind is Target.NODE:
        area = session.get(LifeArea, row.life_area_id) if row.life_area_id else None
        aliases = session.scalars(
            select(NodeAlias.alias).where(NodeAlias.node_id == row.id).order_by(NodeAlias.alias)
        ).all()
        return {
            "name": row.name,
            "description": row.description or "",
            "type": row.type,
            "kind": row.kind,
            "attributes": dict(row.attributes),
            "life_area": area.key if area else None,
            "aliases": [a for a in aliases if a != row.name],
            "also_in": list(row.also_in),
            "chapters": list(row.chapters),
            "owner_set": list(row.owner_set),
        }
    if kind is Target.EDGE:
        return {
            "type": row.type,
            "from_node_id": str(row.from_node_id),
            "to_node_id": str(row.to_node_id),
            "context_event_id": str(row.context_event_id) if row.context_event_id else None,
            "valid_from": _iso(row.valid_from),
            "valid_to": _iso(row.valid_to),
            "attributes": dict(row.attributes),
        }
    if kind is Target.STATEMENT:
        return {
            "text": row.text,
            "kind": row.kind,
            "about_time_text": row.about_time_text,
            "about_from": _iso(row.about_from),
            "about_to": _iso(row.about_to),
        }
    return {"stance": row.stance, "basis": row.basis}


def fingerprint(session: Session, kind: Target, row: Any) -> str:
    if kind is Target.NODE:
        return node_fingerprint(row.type, row.name)
    if kind is Target.STATEMENT:
        return statement_fingerprint(row.source_id, row.quote_start_char, row.quote_end_char)
    if kind is Target.EDGE:
        ends = [get_any(session, Target.NODE, end) for end in (row.from_node_id, row.to_node_id)]
        prints = [node_fingerprint(n.type, n.name) if n else "" for n in ends]
        return edge_fingerprint(row.type, *prints)
    statement = get_any(session, Target.STATEMENT, row.statement_id)
    target_kind = Target.NODE if row.target_kind == "node" else Target.EDGE
    target = get_any(session, target_kind, row.target_id)
    return evidence_fingerprint(
        fingerprint(session, Target.STATEMENT, statement) if statement else "",
        fingerprint(session, target_kind, target) if target else "",
        row.stance,
    )


def source_of(session: Session, kind: Target, row: Any) -> uuid.UUID | None:
    """The source an item came from, so deleting that source also removes its log."""
    if kind is Target.STATEMENT:
        return row.source_id  # type: ignore[no-any-return]
    if kind is Target.EVIDENCE:
        statement = get_any(session, Target.STATEMENT, row.statement_id)
        return statement.source_id if statement else None
    if row.run_id is None:
        return None
    return session.scalar(select(Run.source_id).where(Run.id == row.run_id))


def log(
    session: Session,
    kind: Target,
    row: Any,
    action: Action,
    *,
    print_: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    reason: Reason | None,
) -> ItemEdit:
    entry = ItemEdit(
        user_id=row.user_id,
        target_kind=kind.value,
        target_id=row.id,
        source_id=source_of(session, kind, row),
        fingerprint=print_,
        action=action.value,
        before=before,
        after=after,
        reason=reason.value if reason else None,
    )
    session.add(entry)
    return entry


# --- Evidence as facts, for the rules -------------------------------------------


def _facts(session: Session, target: str, target_id: uuid.UUID) -> list[EvidenceFact]:
    rows = session.execute(
        select(Statement.speaker_role, Evidence.basis, Evidence.stance, Statement.said_at)
        .join(Statement, Statement.id == Evidence.statement_id)
        .where(Evidence.target_kind == target, Evidence.target_id == target_id)
    )
    return [
        EvidenceFact(SpeakerRole(role), EvidenceBasis(basis), EvidenceStance(stance), said_at)
        for role, basis, stance, said_at in rows
    ]


def _hangs_from(node_id: uuid.UUID) -> Any:
    """A relationship hangs from both its ends and from the Event it happened in."""
    return (
        (Edge.from_node_id == node_id)
        | (Edge.to_node_id == node_id)
        | (Edge.context_event_id == node_id)
    )


def _live_edges_of(session: Session, node_id: uuid.UUID) -> list[Edge]:
    return list(
        session.scalars(
            select(Edge).where(
                _hangs_from(node_id),
                Edge.state != RecordState.MERGED.value,
            )
        )
    )


# --- Soft deletion -------------------------------------------------------------


def _soft_delete(rows: Iterable[Any], when: datetime.datetime, reason: Reason | None) -> list[str]:
    ids = []
    for row in rows:
        if row.deleted_at is None:
            row.deleted_at = when
            row.deleted_reason = reason.value if reason else None
            ids.append(str(row.id))
    return ids


def _evidence_of(session: Session, target: str, ids: Iterable[uuid.UUID]) -> list[Evidence]:
    ids = list(ids)
    if not ids:
        return []
    return list(
        session.scalars(
            select(Evidence).where(Evidence.target_kind == target, Evidence.target_id.in_(ids))
        )
    )


def delete(
    session: Session, kind: Target, row: Any, reason: Reason | None, touched: Touched
) -> dict[str, list[str]]:
    """Soft-delete one item and what hangs from it. Returns the cascade, for restore."""
    when = _now()
    cascade: dict[str, list[str]] = {"edges": [], "evidence": []}
    if kind is Target.NODE:
        if row.is_system:
            raise EditRefused("system_node", "This concept is part of the atlas itself.")
        edges = _live_edges_of(session, row.id)
        links = _evidence_of(session, "node", [row.id]) + _evidence_of(
            session, "edge", [e.id for e in edges]
        )
        cascade["edges"] = _soft_delete(edges, when, reason)
        cascade["evidence"] = _soft_delete(links, when, reason)
    elif kind is Target.EDGE:
        cascade["evidence"] = _soft_delete(_evidence_of(session, "edge", [row.id]), when, reason)
    elif kind is Target.STATEMENT:
        links = list(session.scalars(select(Evidence).where(Evidence.statement_id == row.id)))
        for link in links:
            (touched.nodes if link.target_kind == "node" else touched.edges).add(link.target_id)
        cascade["evidence"] = _soft_delete(links, when, reason)
    else:
        (touched.nodes if row.target_kind == "node" else touched.edges).add(row.target_id)
    _soft_delete([row], when, reason)
    return cascade


def same_moment(session: Session, kind: Target, row: Any) -> dict[str, list[str]]:
    """The rows deleted with this one, at the same moment, that hang from it."""
    when = row.deleted_at
    edges: list[uuid.UUID] = []
    if kind is Target.NODE:
        edges = list(
            session.scalars(
                all_rows(
                    select(Edge.id).where(
                        _hangs_from(row.id),
                        Edge.deleted_at == when,
                    )
                )
            )
        )
    if kind is Target.STATEMENT:
        hanging = Evidence.statement_id == row.id
    elif kind in (Target.NODE, Target.EDGE):
        hanging = (Evidence.target_kind == kind.value) & (Evidence.target_id == row.id)
        if edges:
            hanging = hanging | (Evidence.target_kind == "edge") & Evidence.target_id.in_(edges)
    else:
        return {"edges": [], "evidence": []}
    links = session.scalars(
        all_rows(select(Evidence.id).where(hanging, Evidence.deleted_at == when))
    )
    return {"edges": [str(e) for e in edges], "evidence": [str(link) for link in links]}


def restore(session: Session, kind: Target, row: Any, touched: Touched) -> list[str]:
    """Bring back an item and exactly what its delete took with it."""
    if row.deleted_at is None:
        raise EditRefused("not_deleted", "This item is not deleted.")
    last = session.scalars(
        select(ItemEdit)
        .where(
            ItemEdit.target_kind == kind.value,
            ItemEdit.target_id == row.id,
            ItemEdit.action == Action.DELETE.value,
        )
        .order_by(ItemEdit.edited_at.desc(), ItemEdit.id.desc())
    ).first()
    when = row.deleted_at
    # A delete the owner made logs its cascade. One made for them, such as a relationship
    # a type change removed, did not: what went with it is what went at the same moment.
    cascade = (last.after or {}).get("cascade", {}) if last else same_moment(session, kind, row)
    if kind is Target.EDGE:
        blocked = _edge_blocked(session, row)
        if blocked == "merged":
            raise EditRefused("merged", "A concept at one end was merged into another.")
        if blocked:
            raise EditRefused("endpoint_deleted", "Restore the concepts at both ends first.")
        _check_edge_unique(session, row)
    if kind is Target.EVIDENCE:
        blocked = _link_blocked(session, row)
        if blocked == "merged":
            raise EditRefused("merged", "The item this quote supported was merged into another.")
        if blocked:
            raise EditRefused(
                "link_end_deleted", "Restore the quote and the item it supports first."
            )
    row.deleted_at = row.deleted_reason = None
    session.flush()
    restored = [str(row.id)]
    # What went with it comes back only where everything it joins is in the atlas: a
    # relationship whose other end was deleted since stays deleted, and so do its quotes.
    for edge_id in cascade.get("edges", []):
        edge = get_any(session, Target.EDGE, uuid.UUID(edge_id))
        if edge is not None and edge.deleted_at == when and not _edge_blocked(session, edge):
            edge.deleted_at = edge.deleted_reason = None
            touched.edges.add(edge.id)
            restored.append(edge_id)
    session.flush()
    for link_id in cascade.get("evidence", []):
        link = get_any(session, Target.EVIDENCE, uuid.UUID(link_id))
        if link is not None and link.deleted_at == when and not _link_blocked(session, link):
            link.deleted_at = link.deleted_reason = None
            (touched.nodes if link.target_kind == "node" else touched.edges).add(link.target_id)
            restored.append(link_id)
    if kind is Target.NODE:
        touched.nodes.add(row.id)
        if row.embedding is None:
            touched.embed_nodes.add(row.id)
    elif kind is Target.EDGE:
        touched.edges.add(row.id)
    elif kind is Target.STATEMENT and row.embedding is None:
        touched.embed_statements.add(row.id)
    elif kind is Target.EVIDENCE:
        (touched.nodes if row.target_kind == "node" else touched.edges).add(row.target_id)
    return restored


def _edge_blocked(session: Session, edge: Edge) -> str | None:
    """Why a relationship cannot come back: an end, or its Event, is deleted or merged."""
    for end in (edge.from_node_id, edge.to_node_id, edge.context_event_id):
        if end is None:
            continue
        node = get_any(session, Target.NODE, end)
        if node is None or node.deleted_at is not None:
            return "deleted"
        if node.state == RecordState.MERGED.value:
            return "merged"
    return None


def _link_blocked(session: Session, link: Evidence) -> str | None:
    """Why a quote cannot come back: its statement or what it supports is deleted or merged."""
    statement = get_any(session, Target.STATEMENT, link.statement_id)
    target = get_any(
        session, Target.NODE if link.target_kind == "node" else Target.EDGE, link.target_id
    )
    if statement is None or statement.deleted_at or target is None or target.deleted_at:
        return "deleted"
    if target.state == RecordState.MERGED.value:
        return "merged"
    return None


def _has_twin(session: Session, edge: Edge) -> bool:
    """Whether the atlas already holds this relationship as another live row.

    Asked before the row is written: the database refuses the pair as well
    (`uq_edges_active`), but with an error and not with a reason for the owner.
    """
    with session.no_autoflush:
        twins = session.scalar(
            select(func.count())
            .select_from(Edge)
            .where(
                Edge.id != edge.id,
                Edge.type == edge.type,
                Edge.from_node_id == edge.from_node_id,
                Edge.to_node_id == edge.to_node_id,
                Edge.context_event_id.is_(None)
                if edge.context_event_id is None
                else Edge.context_event_id == edge.context_event_id,
                Edge.state == RecordState.ACTIVE.value,
            )
        )
    return bool(twins)


def _check_edge_unique(session: Session, edge: Edge) -> None:
    if _has_twin(session, edge):
        raise EditRefused("relationship_exists", "The same relationship is already in the atlas.")
    session.flush()


# --- Edits -------------------------------------------------------------------------


def _set_aliases(session: Session, node: Node, names: Iterable[str]) -> None:
    wanted = {normalize_name(n): n for n in names if normalize_name(n)}
    wanted.setdefault(node.normalized_name, node.name)
    current = {
        a.normalized_alias: a
        for a in session.scalars(select(NodeAlias).where(NodeAlias.node_id == node.id))
    }
    for normal, alias in current.items():
        if normal not in wanted:
            session.delete(alias)
    for normal, name in wanted.items():
        if normal not in current:
            session.add(
                NodeAlias(
                    user_id=node.user_id, node_id=node.id, alias=name, normalized_alias=normal
                )
            )


def edit_node(
    session: Session,
    node: Node,
    changes: dict[str, Any],
    confirm: bool,
    reason: Reason | None,
    touched: Touched,
) -> dict[str, Any]:
    if node.is_system and set(changes) - {"name", "description", "aliases", "chapters"}:
        raise EditRefused(
            "system_node", "Only the name, description and other names can change here."
        )
    edges = _live_edges_of(session, node.id)
    types = {
        n.id: n.type
        for n in session.scalars(
            select(Node).where(
                Node.id.in_({e.from_node_id for e in edges} | {e.to_node_id for e in edges})
            )
        )
    }
    ends = [
        EdgeEnd(
            key=str(e.id),
            type=e.type,
            from_type=types.get(e.from_node_id, ""),
            to_type=types.get(e.to_node_id, ""),
            from_is_node=e.from_node_id == node.id,
            context_is_node=e.context_event_id == node.id,
        )
        for e in edges
    ]
    current = {"type": node.type, "kind": node.kind, "attributes": dict(node.attributes)}
    change = clean_node_edit(
        current, changes, _facts(session, "node", node.id), ends, confirm=confirm, committed=True
    )
    payload = change.payload
    owner_set = set(node.owner_set)
    names = [
        a for a in session.scalars(select(NodeAlias.alias).where(NodeAlias.node_id == node.id))
    ]
    if "name" in payload and payload["name"] != node.name:
        names.append(node.name)  # The old name stays as another name.
        node.name = payload["name"]
        node.normalized_name = normalize_name(node.name)
        owner_set.add("name")
        touched.embed_nodes.add(node.id)
    if "description" in payload and payload["description"] != (node.description or ""):
        node.description = payload["description"] or None
        touched.embed_nodes.add(node.id)
    for name in ("type", "kind", "attributes"):
        if name in payload:
            setattr(node, name, payload[name])
    if "life_area" in payload:
        if payload["life_area"] is None:
            owner_set.discard("life_area")
        else:
            node.life_area_id = session.scalar(
                select(LifeArea.id).where(LifeArea.key == payload["life_area"])
            )
            owner_set.add("life_area")
    if "also_in" in payload:
        node.also_in = list(payload["also_in"])
    if "chapters" in payload:
        node.chapters = list(payload["chapters"])
    # An echo is for another area: never the home, and never for the owner's own concept.
    home = session.get(LifeArea, node.life_area_id) if node.life_area_id else None
    kept = [a for a in node.also_in if home is None or a != home.key]
    node.also_in = [] if node.attributes.get("is_self") else kept
    if "aliases" in payload:
        # A person stored as "my girlfriend" goes by a name among their other names. It is
        # not in the list the owner was shown, so leaving it out is not taking it away.
        names = [*payload["aliases"], name_on_atlas(session, node)]
    _set_aliases(session, node, names)
    node.owner_set = sorted(owner_set)
    if change.dropped_edges:
        dropped = [e for e in edges if str(e.id) in change.dropped_edges]
        when = _now()
        _soft_delete(dropped, when, Reason.WRONG_TYPE)
        _soft_delete(
            _evidence_of(session, "edge", [e.id for e in dropped]), when, Reason.WRONG_TYPE
        )
    touched.nodes.add(node.id)
    return {"dropped_edges": change.dropped_edges}


def edit_edge(session: Session, edge: Edge, changes: dict[str, Any], touched: Touched) -> None:
    current = snapshot(session, Target.EDGE, edge)
    wanted = {
        str(v)
        for k, v in changes.items()
        if k in ("from_node_id", "to_node_id", "context_event_id") and v
    }
    wanted |= {current["from_node_id"], current["to_node_id"]}
    types = {
        str(n.id): n.type
        for n in session.scalars(
            select(Node).where(
                Node.id.in_([uuid.UUID(w) for w in wanted]), Node.state == RecordState.ACTIVE.value
            )
        )
    }
    payload = clean_edge_edit(current, changes, types)
    for name, value in payload.items():
        if name in ("from_node_id", "to_node_id", "context_event_id"):
            setattr(edge, name, uuid.UUID(value) if value else None)
        elif name in ("valid_from", "valid_to"):
            setattr(edge, name, datetime.date.fromisoformat(value) if value else None)
        else:
            setattr(edge, name, value)
    _check_edge_unique(session, edge)
    touched.edges.add(edge.id)


def edit_statement(
    session: Session, statement: Statement, changes: dict[str, Any], touched: Touched
) -> None:
    payload = clean_statement_edit(changes, snapshot(session, Target.STATEMENT, statement))
    for name, value in payload.items():
        if name in ("about_from", "about_to"):
            setattr(statement, name, datetime.date.fromisoformat(value) if value else None)
        else:
            setattr(statement, name, value)
    if "text" in payload:
        touched.embed_statements.add(statement.id)


def _link_exists(session: Session, link: Evidence, stance: str) -> bool:
    """Whether the same quote is already tied to the same item with `stance`. A deleted
    link counts: `uq_evidence` covers deleted rows too."""
    with session.no_autoflush:
        twins = session.scalar(
            all_rows(
                select(func.count())
                .select_from(Evidence)
                .where(
                    Evidence.id != link.id,
                    Evidence.statement_id == link.statement_id,
                    Evidence.target_kind == link.target_kind,
                    Evidence.target_id == link.target_id,
                    Evidence.stance == stance,
                )
            )
        )
    return bool(twins)


def edit_evidence(
    session: Session, link: Evidence, changes: dict[str, Any], touched: Touched
) -> None:
    extra = set(changes) - {"stance", "basis"}
    if extra:
        raise EditRefused(
            "field_not_editable", "Only the stance and the basis of a link can change."
        )
    try:
        if "stance" in changes:
            stance = EvidenceStance(str(changes["stance"])).value
            if stance != link.stance and _link_exists(session, link, stance):
                raise EditRefused(
                    "link_exists", "This quote is already tied to the item in that way."
                )
            link.stance = stance
        if "basis" in changes:
            link.basis = EvidenceBasis(str(changes["basis"])).value
    except ValueError as error:
        raise EditRefused("invalid_field", "That is not a stance or a basis.") from error
    session.flush()
    (touched.nodes if link.target_kind == "node" else touched.edges).add(link.target_id)


# --- Merge and split -------------------------------------------------------------


def _move_links(
    session: Session,
    links: Iterable[Evidence],
    target: str,
    target_id: uuid.UUID,
    when: datetime.datetime,
    moved: list[str],
    dropped: list[str],
) -> None:
    """Move evidence links to another item. A link it already has, deleted or not, is dropped."""
    have = {
        (link.statement_id, link.stance)
        for link in session.scalars(
            all_rows(
                select(Evidence).where(
                    Evidence.target_kind == target, Evidence.target_id == target_id
                )
            )
        )
    }
    for link in links:
        if (link.statement_id, link.stance) in have:
            dropped += _soft_delete([link], when, Reason.DUPLICATE)
        else:
            link.target_id = target_id
            have.add((link.statement_id, link.stance))
            moved.append(str(link.id))
    session.flush()


def merge(
    session: Session, node: Node, into: Node, touched: Touched, reason: Reason | None
) -> dict[str, Any]:
    """Fold `node` into `into`: its quotes, relationships and names move; it is marked merged."""
    if node.id == into.id:
        raise EditRefused("same_concept", "A concept cannot be merged into itself.")
    if node.is_system:
        raise EditRefused("system_node", "This concept is part of the atlas itself.")
    if node.type != into.type:
        raise EditRefused("types_differ", "Only concepts of the same type can be merged.")
    if into.state != RecordState.ACTIVE.value:
        raise EditRefused("item_not_found", "The concept to merge into is not in the atlas.")
    when = _now()
    moved: list[str] = []
    dropped: list[str] = []
    repointed: list[str] = []
    folded: list[str] = []
    # The owner's word on either one outlives the merge. Their dates move with the quotes.
    chapters = [*node.chapters, *into.chapters]
    if chapters:
        chapters = [*placed(session, node).chapters, *placed(session, into).chapters]
        into.chapters = [c.value for c in in_order(Chapter(c) for c in chapters)]
    _move_links(
        session, _evidence_of(session, "node", [node.id]), "node", into.id, when, moved, dropped
    )

    def swap(end: uuid.UUID | None) -> uuid.UUID | None:
        return into.id if end == node.id else end

    edges = list(
        session.scalars(
            select(Edge).where(
                (Edge.from_node_id == node.id)
                | (Edge.to_node_id == node.id)
                | (Edge.context_event_id == node.id),
                Edge.state != RecordState.MERGED.value,
            )
        )
    )
    for edge in edges:
        ends = (swap(edge.from_node_id), swap(edge.to_node_id), swap(edge.context_event_id))
        if ends[0] == ends[1]:  # A relationship between the two would join the concept to itself.
            dropped += _soft_delete([edge], when, Reason.DUPLICATE)
            dropped += _soft_delete(
                _evidence_of(session, "edge", [edge.id]), when, Reason.DUPLICATE
            )
            continue
        twin = session.scalars(
            select(Edge).where(
                Edge.id != edge.id,
                Edge.type == edge.type,
                Edge.from_node_id == ends[0],
                Edge.to_node_id == ends[1],
                Edge.context_event_id.is_(None)
                if ends[2] is None
                else Edge.context_event_id == ends[2],
                Edge.state == RecordState.ACTIVE.value,
            )
        ).first()
        if twin is None:
            edge.from_node_id, edge.to_node_id = ends[0], ends[1]  # type: ignore[assignment]
            edge.context_event_id = ends[2]
            repointed.append(str(edge.id))
        else:
            links = _evidence_of(session, "edge", [edge.id])
            _move_links(session, links, "edge", twin.id, when, moved, dropped)
            edge.state = RecordState.MERGED.value
            folded.append(str(edge.id))
            touched.edges.add(twin.id)
        touched.edges.add(edge.id)
    names = session.scalars(
        select(NodeAlias.alias).where(NodeAlias.node_id.in_([node.id, into.id]))
    ).all()
    _set_aliases(session, into, [*names, node.name])
    node.state = RecordState.MERGED.value
    node.merged_into_id = into.id
    touched.nodes |= {node.id, into.id}
    return {
        "into": str(into.id),
        "evidence": moved,
        "edges": repointed,
        "folded_edges": folded,
        "dropped": dropped,
    }


def split(
    session: Session,
    node: Node,
    statement_ids: list[uuid.UUID],
    changes: dict[str, Any],
    touched: Touched,
) -> Node:
    """Move the quotes from these statements to a new concept."""
    links = _evidence_of(session, "node", [node.id])
    moving = [link for link in links if link.statement_id in set(statement_ids)]
    if not moving or len(moving) == len(links):
        raise EditRefused("split_needs_both", "Choose some of the quotes, not none and not all.")
    fresh = {
        "name": changes.get("name") or node.name,
        "type": changes.get("type", node.type),
        **changes,
    }
    current = {"type": node.type, "kind": node.kind, "attributes": dict(node.attributes)}
    statements = {
        s.id: s
        for s in session.scalars(
            select(Statement).where(Statement.id.in_([link.statement_id for link in moving]))
        )
    }
    facts = [
        EvidenceFact(
            SpeakerRole(statements[link.statement_id].speaker_role),
            EvidenceBasis(link.basis),
            EvidenceStance(link.stance),
            statements[link.statement_id].said_at,
        )
        for link in moving
    ]
    payload = clean_node_edit(current, fresh, facts, [], confirm=True).payload
    first = min(moving, key=lambda link: (statements[link.statement_id].said_at, link.id))
    new = Node(
        id=new_id(),
        user_id=node.user_id,
        type=payload.get("type", node.type),
        name=payload["name"],
        normalized_name=normalize_name(payload["name"]),
        description=payload.get("description") or None,
        kind=payload.get("kind", node.kind),
        attributes=payload.get("attributes", dict(node.attributes)),
        status="hypothesis",
        schema_version=VOCABULARY_VERSION,
        # Owned by the run of its earliest quote, so retracting that run stays exact.
        run_id=first.run_id,
        owner_set=["name"],
    )
    session.add(new)
    session.flush()
    _set_aliases(session, new, [new.name])
    for link in moving:
        link.target_id = new.id
    touched.nodes |= {node.id, new.id}
    touched.embed_nodes.add(new.id)
    return new


# --- The job ---------------------------------------------------------------------


def perform(session: Session, request: Request, embedder: Embedder | None) -> None:
    """Run one item job. Raises EditRefused or RuleViolation, which roll it all back.

    Without an embedder it is a check: the API runs it in a savepoint it rolls back.
    """
    touched = Touched()
    kind, action = request.kind, request.action
    if action is Action.RESTORE:
        row = get_any(session, kind, request.id)
        if row is None:
            raise EditRefused("item_not_found", "No such item.")
        print_ = fingerprint(session, kind, row)
        restored = restore(session, kind, row, touched)
        log(
            session,
            kind,
            row,
            action,
            print_=print_,
            before=None,
            after={"restored": restored},
            reason=None,
        )
    else:
        row = get_live(session, kind, request.id)
        print_ = fingerprint(session, kind, row)
        before = snapshot(session, kind, row)
        after: dict[str, Any]
        if action is Action.DELETE:
            after = {"cascade": delete(session, kind, row, request.reason, touched)}
        elif action is Action.EDIT:
            extra: dict[str, Any] = {}
            if kind is Target.NODE:
                extra = edit_node(
                    session, row, request.changes, request.confirm, request.reason, touched
                )
            elif kind is Target.EDGE:
                edit_edge(session, row, request.changes, touched)
            elif kind is Target.STATEMENT:
                edit_statement(session, row, request.changes, touched)
            else:
                edit_evidence(session, row, request.changes, touched)
            session.flush()
            after = {**snapshot(session, kind, row), **extra}
        elif action is Action.MERGE and kind is Target.NODE and request.into:
            into = get_live(session, Target.NODE, request.into)
            after = merge(session, row, into, touched, request.reason)
        elif action is Action.SPLIT and kind is Target.NODE:
            new = split(session, row, request.statement_ids, request.changes, touched)
            after = {
                "new_node": str(new.id),
                "statement_ids": [str(s) for s in request.statement_ids],
            }
            log(
                session,
                Target.NODE,
                new,
                action,
                print_=fingerprint(session, Target.NODE, new),
                before=None,
                after={"split_from": str(row.id)},
                reason=request.reason,
            )
        else:
            raise EditRefused("action_not_allowed", "That cannot be done to this item.")
        if request.proposed_by is not None:
            after[PROPOSED] = str(request.proposed_by)
        log(
            session,
            kind,
            row,
            action,
            print_=print_,
            before=before,
            after=after,
            reason=request.reason,
        )
    finish(session, touched, embedder, row.user_id)


def finish(
    session: Session, touched: Touched, embedder: Embedder | None, user_id: uuid.UUID | None
) -> None:
    """Recompute everything touched under the commit-time rules, embed changed text and
    update the map. Without an embedder and a user (a check, or a commit whose own embed
    and place stages follow) only the recompute runs."""
    session.flush()
    atlas_store.recompute(session, touched.nodes, touched.edges, strict=True)
    if embedder is None or user_id is None:
        return
    # Imported here: both modules import the pipeline runner, which imports this module.
    from atlas.pipeline.commit import embed_rows
    from atlas.pipeline.place import place_new_concepts

    statements = list(
        session.scalars(select(Statement).where(Statement.id.in_(touched.embed_statements)))
    )
    nodes = list(session.scalars(select(Node).where(Node.id.in_(touched.embed_nodes))))
    if statements or nodes:
        embed_rows(embedder, statements, nodes)
    place_new_concepts(session, user_id)
    session.flush()


# --- Deleted items: the list, and purging them for good ---------------------------


@dataclass
class DeletedItem:
    kind: Target
    row: Any
    also_deleted: int


def deleted_items(session: Session) -> list[DeletedItem]:
    """Every deletion, newest first. Rows that went with another are counted under it."""
    rows: dict[Target, list[Any]] = {
        kind: list(
            session.scalars(
                all_rows(
                    select(model)
                    .where(model.deleted_at.is_not(None))
                    .order_by(model.deleted_at.desc(), model.id)
                )
            )
        )
        for kind, model in MODELS.items()
    }
    logs: dict[uuid.UUID, ItemEdit] = {}
    for entry in session.scalars(
        select(ItemEdit)
        .where(ItemEdit.action == Action.DELETE.value)
        .order_by(ItemEdit.edited_at, ItemEdit.id)
    ):
        logs[entry.target_id] = entry  # The newest delete of each item wins.
    nested: set[str] = set()
    groups: list[tuple[Target, Any, set[str]]] = []
    for kind in (Target.NODE, Target.STATEMENT, Target.EDGE, Target.EVIDENCE):
        for row in rows[kind]:
            if str(row.id) in nested:
                continue
            log_entry = logs.get(row.id)
            cascade = (
                (log_entry.after or {}).get("cascade", {})
                if log_entry
                else same_moment(session, kind, row)
            )
            claimed = {i for ids in cascade.values() for i in ids}
            nested |= claimed
            groups.append((kind, row, claimed))
    still = {str(row.id) for kind_rows in rows.values() for row in kind_rows}
    # Kinds are walked so a row is always reached after whatever it went with.
    items = [DeletedItem(kind, row, len(claimed & still)) for kind, row, claimed in groups]
    items.sort(key=lambda item: (item.row.deleted_at, item.row.id), reverse=True)
    return items


def purge(session: Session) -> dict[str, int]:
    """Remove every soft-deleted row for good. The edit log is kept (rule 20)."""
    counts: dict[str, int] = {}
    # Links first, then what they point at; a concept last, so its relationships are gone.
    for kind in (Target.EVIDENCE, Target.EDGE, Target.STATEMENT, Target.NODE):
        model = MODELS[kind]
        ids = list(session.scalars(all_rows(select(model.id).where(model.deleted_at.is_not(None)))))
        if ids and kind is Target.NODE:
            # What was derived from a concept goes before the concept does.
            atlas_store.drop_derived_citing(session, ids)
        if ids:
            session.execute(sql_delete(model).where(model.id.in_(ids)))
        counts[kind.value] = len(ids)
    session.flush()
    return counts


# --- Surviving a reprocess --------------------------------------------------------


def kept_drafts(
    session: Session, run_id: uuid.UUID, drafts: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """A statements run's drafts as the owner left its statements (rule 19).

    A reprocess from the concepts stage keeps the statement rows, so it works from
    them: a statement the owner deleted is left out, and one they edited carries the
    edit. Until the run has written its statements the drafts are unchanged.

    A statement with no row is one that was never written (rejected in review, or not
    committed yet) and stays a draft; unless the log shows the owner deleted it, in
    which case it was purged since and must not come back.
    """
    rows = {
        str(row.id): row
        for row in session.scalars(all_rows(select(Statement).where(Statement.run_id == run_id)))
    }
    missing = [draft["id"] for draft in drafts if draft["id"] not in rows]
    purged = _deleted_by_owner(session, missing) if missing else set()
    kept = []
    for draft in drafts:
        row = rows.get(draft["id"])
        if row is None:
            if draft["id"] not in purged:
                kept.append(draft)
        elif row.deleted_at is None:
            kept.append({**draft, **snapshot(session, Target.STATEMENT, row)})
    return kept


def _deleted_by_owner(session: Session, statement_ids: list[str]) -> set[str]:
    """Which of these statements the log says the owner deleted. A statement is only
    ever deleted by name, never as part of deleting something else, and the log
    outlives a purge (D-071)."""
    return {
        str(target_id)
        for target_id in session.scalars(
            select(ItemEdit.target_id).where(
                ItemEdit.action == Action.DELETE.value,
                ItemEdit.target_kind == Target.STATEMENT.value,
                ItemEdit.target_id.in_([uuid.UUID(value) for value in statement_ids]),
            )
        )
    }


def reapply(session: Session, source_id: uuid.UUID, run_ids: Iterable[uuid.UUID]) -> int:
    """Re-apply the owner's edits and deletes to rows a commit has just recreated.

    A reprocess retracts a source's rows and writes them again from the model's
    output. Each logged edit or delete on that source's items is matched, in the order
    it was made, to a recreated row by fingerprint and applied again. Merges and splits
    act across concepts and are not re-applied. Returns how many were applied.
    """
    run_ids = list(run_ids)
    session.flush()
    fresh: dict[Target, list[Any]] = {
        Target.STATEMENT: list(
            session.scalars(all_rows(select(Statement).where(Statement.run_id.in_(run_ids))))
        ),
        Target.NODE: list(session.scalars(all_rows(select(Node).where(Node.run_id.in_(run_ids))))),
        Target.EDGE: list(session.scalars(all_rows(select(Edge).where(Edge.run_id.in_(run_ids))))),
        Target.EVIDENCE: list(
            session.scalars(all_rows(select(Evidence).where(Evidence.run_id.in_(run_ids))))
        ),
    }
    if not any(fresh.values()):
        return 0
    fresh_ids = {row.id for rows in fresh.values() for row in rows}
    edits = session.scalars(
        select(ItemEdit)
        .where(
            ItemEdit.source_id == source_id,
            ItemEdit.action.in_([Action.EDIT.value, Action.DELETE.value, Action.RESTORE.value]),
        )
        .order_by(ItemEdit.edited_at, ItemEdit.id)
    ).all()
    applied = 0
    for edit in edits:
        if REAPPLIED in (edit.after or {}) or edit.target_id in fresh_ids:
            continue
        kind = Target(edit.target_kind)
        row = next(
            (r for r in fresh[kind] if fingerprint(session, kind, r) == edit.fingerprint), None
        )
        if row is None:
            continue
        reason = Reason(edit.reason) if edit.reason else None
        try:
            with session.begin_nested():
                touched = Touched()
                before = snapshot(session, kind, row)
                action = Action(edit.action)
                if action is Action.DELETE and row.deleted_at is None:
                    after: dict[str, Any] = {"cascade": delete(session, kind, row, reason, touched)}
                elif action is Action.RESTORE and row.deleted_at is not None:
                    after = {"restored": restore(session, kind, row, touched)}
                elif action is Action.EDIT and row.deleted_at is None:
                    changes = {
                        k: v
                        for k, v in (edit.after or {}).items()
                        if k in (edit.before or {})
                        and (edit.before or {}).get(k) != v
                        and k != "owner_set"
                    }
                    if kind is Target.NODE:
                        edit_node(session, row, changes, True, reason, touched)
                    elif kind is Target.EDGE:
                        edit_edge(session, row, changes, touched)
                    elif kind is Target.STATEMENT:
                        edit_statement(session, row, changes, touched)
                    else:
                        edit_evidence(session, row, changes, touched)
                    after = snapshot(session, kind, row)
                else:
                    continue
                log(
                    session,
                    kind,
                    row,
                    action,
                    print_=edit.fingerprint,
                    before=before,
                    after={**after, REAPPLIED: str(edit.id)},
                    reason=reason,
                )
                # Inside the savepoint: an edit that now breaks a rule is undone alone,
                # instead of failing the commit of the whole source.
                finish(session, touched, None, None)
                applied += 1
        except (EditRefused, RuleViolation):
            continue  # The edit no longer fits what the model proposed; it stays logged.
    return applied


__all__ = [
    "Action",
    "EditRefused",
    "Request",
    "Target",
    "kept_drafts",
    "perform",
    "reapply",
]
