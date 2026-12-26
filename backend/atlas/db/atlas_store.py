"""Writes to the atlas that must stay exact: recomputing derived fields and retraction.

Everything here runs inside the caller's user-scoped transaction. Recompute reads
live rows only. Retraction removes exactly what a run wrote, soft-deleted rows
included, so its reads are marked `all_rows`.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from sqlalchemy import DateTime, delete, func, insert, literal, or_, select, update
from sqlalchemy.orm import Session

from atlas.db.live import DERIVED_EDGE_TYPES, DERIVED_NODE_TYPES, all_rows, with_derived
from atlas.db.models import (
    Edge,
    Evidence,
    HomeworkItem,
    Insight,
    ItemEdit,
    LifeArea,
    MediaFile,
    Node,
    NodeAlias,
    ResolutionDecision,
    Run,
    Source,
    Statement,
    Transcript,
)
from atlas.domain import rules
from atlas.domain.generated.vocabulary import (
    EvidenceBasis,
    EvidenceStance,
    RecordState,
    SpeakerRole,
)
from atlas.domain.rules import EvidenceFact, RuleViolation

NODE = "node"
EDGE = "edge"


@dataclass
class Retraction:
    """What a retraction removed. Counts only; safe to log."""

    statements: int = 0
    evidence: int = 0
    nodes_deleted: int = 0
    edges_deleted: int = 0
    nodes_marked: int = 0
    edges_marked: int = 0
    storage_keys: list[str] = field(default_factory=list)


def _facts(
    session: Session, kind: str, ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[EvidenceFact]]:
    ids = list(ids)
    facts: dict[uuid.UUID, list[EvidenceFact]] = defaultdict(list)
    if not ids:
        return facts
    rows = session.execute(
        select(
            Evidence.target_id,
            Statement.speaker_role,
            Evidence.basis,
            Evidence.stance,
            Statement.said_at,
            Evidence.confidence,
            Evidence.life_area_weights,
        )
        .join(Statement, Statement.id == Evidence.statement_id)
        .where(Evidence.target_kind == kind, Evidence.target_id.in_(ids))
    )
    for target_id, role, basis, stance, said_at, confidence, weights in rows:
        facts[target_id].append(
            EvidenceFact(
                speaker_role=SpeakerRole(role),
                basis=EvidenceBasis(basis),
                stance=EvidenceStance(stance),
                said_at=said_at,
                confidence=confidence,
                life_area_weights=weights,
            )
        )
    return facts


def recompute(
    session: Session,
    node_ids: Iterable[uuid.UUID] = (),
    edge_ids: Iterable[uuid.UUID] = (),
    *,
    strict: bool = True,
) -> None:
    """Recompute noticed_by, status, counts, dates and life-area weights from evidence.

    With `strict` (a commit), a diagnosis nobody stated raises RuleViolation, which
    rolls the whole source back. Without it (a retraction), such a node is marked
    retracted instead. A row with no evidence left is marked retracted unless the
    system created it.
    """
    session.flush()
    node_ids, edge_ids = set(node_ids), set(edge_ids)
    areas = {area.key: area.id for area in session.scalars(select(LifeArea))}

    node_facts = _facts(session, NODE, node_ids)
    for node in session.scalars(select(Node).where(Node.id.in_(node_ids))):
        facts = node_facts.get(node.id, [])
        computed = rules.compute(facts)
        unstated_diagnosis = (
            node.state != RecordState.MERGED.value
            and rules.is_diagnosis(node.type, node.kind)
            and not rules.diagnosis_allowed(facts)
        )
        already_retracted = node.state == RecordState.RETRACTED.value
        if unstated_diagnosis and strict and not already_retracted:
            raise RuleViolation("diagnosis_without_explicit_statement")
        if unstated_diagnosis:
            # Retract before the status changes, so an active diagnosis is never a hypothesis.
            node.state = RecordState.RETRACTED.value
        node.evidence_count = computed.evidence_count
        node.first_seen_at = computed.first_seen_at
        node.last_seen_at = computed.last_seen_at
        if node.is_system and not facts:
            continue  # A system node keeps its seeded status and place.
        node.noticed_by = computed.noticed_by
        node.status = computed.status.value
        node.confidence = computed.confidence
        if not node.is_system or computed.life_area_weights:
            node.life_area_weights = computed.life_area_weights
            if "life_area" not in node.owner_set:  # A home the owner pinned stays.
                node.life_area_id = areas.get(computed.home_area.value)
        if node.state == RecordState.MERGED.value or unstated_diagnosis:
            continue
        if not facts and not node.is_system:
            node.state = RecordState.RETRACTED.value
        elif node.state == RecordState.RETRACTED.value:
            node.state = RecordState.ACTIVE.value

    edge_facts = _facts(session, EDGE, edge_ids)
    for edge in session.scalars(select(Edge).where(Edge.id.in_(edge_ids))):
        facts = edge_facts.get(edge.id, [])
        computed = rules.compute(facts)
        edge.noticed_by = computed.noticed_by
        edge.status = computed.status.value
        edge.evidence_count = computed.evidence_count
        edge.first_seen_at = computed.first_seen_at
        edge.last_seen_at = computed.last_seen_at
        edge.confidence = computed.confidence
        if not facts:
            edge.state = RecordState.RETRACTED.value
        elif edge.state == RecordState.RETRACTED.value:
            edge.state = RecordState.ACTIVE.value
    session.flush()


def _evidence_counts(session: Session, kind: str, ids: set[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not ids:
        return {}
    rows = session.execute(
        all_rows(
            select(Evidence.target_id, func.count())
            .where(Evidence.target_kind == kind, Evidence.target_id.in_(ids))
            .group_by(Evidence.target_id)
        )
    )
    return {target_id: count for target_id, count in rows}


def _adopt(
    session: Session, model: type[Node] | type[Edge], kind: str, ids: set[uuid.UUID]
) -> None:
    """Re-attribute surviving rows to the run of their earliest remaining evidence."""
    for row_id in ids:
        run_id = session.execute(
            all_rows(
                select(Evidence.run_id)
                .join(Statement, Statement.id == Evidence.statement_id)
                .where(Evidence.target_kind == kind, Evidence.target_id == row_id)
                .order_by(Statement.said_at, Evidence.id)
                .limit(1)
            )
        ).scalar_one()
        session.execute(update(model).where(model.id == row_id).values(run_id=run_id))


def drop_derived_citing(session: Session, node_ids: Iterable[uuid.UUID]) -> int:
    """Remove every derived item (a pattern, a tension, a blind spot) that cites one of
    these concepts, before the concepts are removed for good.

    A derived item is stored whole or not at all: without this, removing a concept
    would take the item's link to it and leave the rest standing as if it were all
    there was. The analysis jobs run again afterwards and write what still holds.
    """
    node_ids = set(node_ids)
    if not node_ids:
        return 0
    citing = set(
        session.scalars(
            with_derived(
                select(Edge.from_node_id)
                .join(Node, Node.id == Edge.from_node_id)
                .where(
                    Edge.type.in_(DERIVED_EDGE_TYPES),
                    Edge.to_node_id.in_(node_ids),
                    Node.type.in_(DERIVED_NODE_TYPES),
                )
            )
        )
    )
    if citing:
        session.execute(delete(Node).where(Node.id.in_(citing)))
    return len(citing)


def retract_run(session: Session, run_id: uuid.UUID) -> Retraction:
    """Remove exactly what one run wrote, then recompute everything it touched."""
    session.flush()
    result = Retraction()

    statement_ids = select(Statement.id).where(Statement.run_id == run_id)
    touching = (Evidence.run_id == run_id) | Evidence.statement_id.in_(statement_ids)
    touched: dict[str, set[uuid.UUID]] = {NODE: set(), EDGE: set()}
    for kind, target_id in session.execute(
        all_rows(select(Evidence.target_kind, Evidence.target_id).where(touching))
    ):
        touched[kind].add(target_id)
    created_nodes = set(session.scalars(all_rows(select(Node.id).where(Node.run_id == run_id))))
    created_edges = set(session.scalars(all_rows(select(Edge.id).where(Edge.run_id == run_id))))

    result.evidence = session.execute(delete(Evidence).where(touching)).rowcount  # type: ignore[attr-defined]
    result.statements = session.execute(
        delete(Statement).where(Statement.run_id == run_id)
    ).rowcount  # type: ignore[attr-defined]
    session.execute(delete(ResolutionDecision).where(ResolutionDecision.run_id == run_id))
    session.execute(delete(NodeAlias).where(NodeAlias.run_id == run_id))

    # Relationships first: deleting a node would take its relationships with it.
    edge_counts = _evidence_counts(session, EDGE, created_edges)
    dead_edges = {edge_id for edge_id in created_edges if not edge_counts.get(edge_id)}
    # A concept another source's retraction left behind only because one of these
    # relationships still hung from it: once the relationship goes, so does it.
    leftover: set[uuid.UUID] = set()
    if dead_edges:
        ends = {
            node_id
            for row in session.execute(
                all_rows(
                    select(Edge.from_node_id, Edge.to_node_id, Edge.context_event_id).where(
                        Edge.id.in_(dead_edges)
                    )
                )
            )
            for node_id in row
            if node_id is not None
        }
        leftover = set(
            session.scalars(
                all_rows(
                    select(Node.id).where(
                        Node.id.in_(ends),
                        Node.state == RecordState.RETRACTED.value,
                        Node.is_system.is_(False),
                        # Only one whose own run is gone or retracted: a concept a
                        # live run made is that run's to remove.
                        or_(
                            Node.run_id.is_(None),
                            Node.run_id.in_(select(Run.id).where(Run.status == "retracted")),
                        ),
                    )
                )
            )
        )
        session.execute(delete(Edge).where(Edge.id.in_(dead_edges)))
    _adopt(session, Edge, EDGE, created_edges - dead_edges)

    candidates = created_nodes | leftover
    node_counts = _evidence_counts(session, NODE, candidates)
    in_use = set(
        session.scalars(
            all_rows(select(Edge.from_node_id).where(Edge.from_node_id.in_(candidates)))
        )
    ) | set(
        session.scalars(all_rows(select(Edge.to_node_id).where(Edge.to_node_id.in_(candidates))))
    )
    in_use |= {
        node_id
        for node_id in session.scalars(
            all_rows(select(Edge.context_event_id).where(Edge.context_event_id.in_(candidates)))
        )
        if node_id is not None
    }
    dead_nodes = {
        node_id for node_id in candidates if not node_counts.get(node_id) and node_id not in in_use
    }
    if dead_nodes:
        drop_derived_citing(session, dead_nodes)
        session.execute(delete(Node).where(Node.id.in_(dead_nodes)))
    _adopt(session, Node, NODE, {n for n in created_nodes - dead_nodes if node_counts.get(n)})
    result.nodes_deleted, result.edges_deleted = len(dead_nodes), len(dead_edges)

    session.expire_all()
    remaining_nodes = (touched[NODE] | created_nodes) - dead_nodes
    remaining_edges = (touched[EDGE] | created_edges) - dead_edges
    before_nodes = _retracted(session, Node, remaining_nodes)
    before_edges = _retracted(session, Edge, remaining_edges)
    recompute(session, remaining_nodes, remaining_edges, strict=False)
    result.nodes_marked = len(_retracted(session, Node, remaining_nodes) - before_nodes)
    result.edges_marked = len(_retracted(session, Edge, remaining_edges) - before_edges)

    session.execute(
        update(Run).where(Run.id == run_id).values(status="retracted", finished_at=func.now())
    )
    session.flush()
    return result


def _retracted(
    session: Session, model: type[Node] | type[Edge], ids: set[uuid.UUID]
) -> set[uuid.UUID]:
    if not ids:
        return set()
    return set(
        session.scalars(
            select(model.id).where(model.id.in_(ids), model.state == RecordState.RETRACTED.value)
        )
    )


def retract_source(session: Session, source_id: uuid.UUID) -> Retraction:
    """Retract every run of a source, then delete the source and all that hangs from it.

    Returns the storage keys of its media; the caller deletes those objects after
    the transaction commits.
    """
    total = Retraction()
    runs = session.scalars(
        select(Run.id)
        .where(Run.source_id == source_id)
        .order_by(Run.started_at.desc(), Run.id.desc())
    ).all()
    for run_id in runs:
        part = retract_run(session, run_id)
        total.statements += part.statements
        total.evidence += part.evidence
        total.nodes_deleted += part.nodes_deleted
        total.edges_deleted += part.edges_deleted
        total.nodes_marked += part.nodes_marked
        total.edges_marked += part.edges_marked
    total.storage_keys = list(
        session.scalars(select(MediaFile.storage_key).where(MediaFile.source_id == source_id))
    ) + [
        key
        for key in session.scalars(
            select(Transcript.raw_response_key).where(Transcript.source_id == source_id)
        )
        if key
    ]
    _rehome_edit_log(session, source_id)
    # What it proposed for the owner's homework and nobody answered goes with it. What
    # the owner took is theirs and stays.
    session.execute(
        delete(HomeworkItem).where(
            HomeworkItem.from_source_id == source_id, HomeworkItem.state == "proposed"
        )
    )
    # ... with the runs that proposed it, and those that asked about it, which name the
    # source they were for.
    session.execute(
        delete(Run).where(
            Run.kind.in_(["insight.homework_proposals", "insight.questions"]),
            Run.raw_output["source_id"].astext == str(source_id),
        )
    )
    # A summary written about the source goes with it, and so does the run that wrote it.
    session.execute(
        delete(Run).where(Run.id.in_(select(Insight.run_id).where(Insight.source_id == source_id)))
    )
    session.execute(delete(Source).where(Source.id == source_id))
    session.flush()
    session.expire_all()
    return total


def canonical(session: Session, node_id: uuid.UUID) -> uuid.UUID:
    """Follow a soft merge to the node that now stands for this one."""
    for _ in range(10):
        merged_into = session.scalar(select(Node.merged_into_id).where(Node.id == node_id))
        if merged_into is None:
            return node_id
        node_id = merged_into
    return node_id


def _rehome_edit_log(session: Session, source_id: uuid.UUID) -> None:
    """Keep the owner's edit log of every concept and relationship that outlives the
    source about to be deleted.

    A log row hangs from the source whose run made the item, so that a reprocess can
    put the owner's edits back and deleting the source removes its content (D-065).
    An item other sources still support has by now been handed to one of their runs;
    its log follows it there, or hangs from no source when no run holds the item.
    The log is append only and the application may not update it, so each row is
    written again as it was, under the same id, in place of the old one. The log of
    an item that went with the source is left to go with it.
    """
    for kind, model in ((NODE, Node), (EDGE, Edge)):
        entries = session.scalars(
            select(ItemEdit).where(ItemEdit.source_id == source_id, ItemEdit.target_kind == kind)
        ).all()
        if not entries:
            continue
        homes = {
            item_id: None if home == source_id else home
            for item_id, home in session.execute(
                all_rows(
                    select(model.id, Run.source_id)
                    .outerjoin(Run, Run.id == model.run_id)
                    .where(model.id.in_({entry.target_id for entry in entries}))
                )
            )
        }
        kept = [
            {
                "id": entry.id,
                "user_id": entry.user_id,
                "created_at": entry.created_at,
                "target_kind": entry.target_kind,
                "target_id": entry.target_id,
                "source_id": homes[entry.target_id],
                "fingerprint": entry.fingerprint,
                "action": entry.action,
                "before": entry.before,
                "after": entry.after,
                "reason": entry.reason,
                "edited_at": entry.edited_at,
            }
            for entry in entries
            if entry.target_id in homes
        ]
        if not kept:
            continue
        session.execute(delete(ItemEdit).where(ItemEdit.id.in_([row["id"] for row in kept])))
        session.execute(insert(ItemEdit), kept)


def redate_source(session: Session, source_id: uuid.UUID) -> int:
    """Move a source's statements to its current date and recompute what they support.

    A statement's time is the source's date plus the quote's offset into the recording,
    as at commit, so running this twice changes nothing. First and last seen on every
    concept and relationship the source supports follow. Dates the model worked out
    from the old date (a period a statement is about, an event's day) are not changed;
    only extracting again redoes those.
    """
    source = session.get(Source, source_id)
    if source is None:
        return 0
    offset = func.make_interval(0, 0, 0, 0, 0, 0, func.coalesce(Statement.start_ms, 0) / 1000.0)
    moved = session.execute(
        update(Statement)
        .where(Statement.source_id == source_id)
        .values(said_at=literal(source.occurred_at, DateTime(timezone=True)) + offset)
        .execution_options(synchronize_session=False)
    ).rowcount  # type: ignore[attr-defined]
    session.expire_all()
    touched: dict[str, set[uuid.UUID]] = {NODE: set(), EDGE: set()}
    rows = session.execute(
        select(Evidence.target_kind, Evidence.target_id)
        .join(Statement, Statement.id == Evidence.statement_id)
        .where(Statement.source_id == source_id)
    )
    for kind, target_id in rows:
        touched[kind].add(target_id)
    recompute(session, touched[NODE], touched[EDGE], strict=False)
    return int(moved)
