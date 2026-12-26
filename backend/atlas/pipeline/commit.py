"""The commit transaction, and embedding after it.

Each source commits in one transaction: statements, new nodes, new relationships
and evidence links are inserted, computed fields are recomputed for everything
touched, and the hypothesis and diagnosis rules are enforced. If any step fails,
nothing from the source is written.
"""

import datetime
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db import atlas_store
from atlas.db.live import all_rows
from atlas.db.models import (
    Edge,
    Evidence,
    Node,
    NodeAlias,
    ResolutionDecision,
    Run,
    Segment,
    Source,
    Statement,
)
from atlas.db.models import LifeArea as LifeAreaRow
from atlas.domain import rules
from atlas.domain.generated.vocabulary import (
    VOCABULARY_VERSION,
    EvidenceBasis,
    EvidenceStance,
    NodeType,
    RecordState,
    SpeakerRole,
)
from atlas.domain.rules import EvidenceFact
from atlas.domain.text import normalize_name
from atlas.pipeline.concepts import latest_run
from atlas.pipeline.review import carry_forward, existing_node, rulings
from atlas.pipeline.runner import StageContext
from atlas.pipeline.segments import quote_time
from atlas.pipeline.sources import is_test_data
from atlas.pipeline.stages import REMATCH, Next, Outcome, Stage
from atlas.pipeline.statements import batch_of
from atlas.providers.base import Embedder
from atlas.review.changes import make_changes
from atlas.review.edits import kept_drafts, reapply
from atlas.review.items import apply_rulings

EMBED_BATCH = 64


def _date(value: object) -> datetime.date | None:
    return datetime.date.fromisoformat(value) if isinstance(value, str) else None


def insert_statements(
    ctx: StageContext, run: Run, drafts: list[dict[str, Any]]
) -> dict[str, tuple[str, datetime.datetime]]:
    """Write the validated statements. Returns each one's speaker role and time.

    A reprocess from the concepts stage keeps the statements run and its rows, and the
    owner may decide differently the second time. So the rows are brought in line with
    the drafts: one with no row is inserted (it was rejected before and is approved
    now), one whose row is live takes the draft's fields (an edit made in review), and
    a live row with no draft is removed (it was written before and is rejected now).
    A row the owner deleted by hand is left exactly as it is.
    """
    segments = {
        str(s.id): s
        for s in ctx.session.scalars(select(Segment).where(Segment.source_id == ctx.source.id))
    }
    # What this run has already written, deleted rows included.
    written = {
        row.id: row
        for row in ctx.session.scalars(
            all_rows(select(Statement).where(Statement.run_id == run.id))
        )
    }
    facts: dict[str, tuple[str, datetime.datetime]] = {}
    wanted: set[uuid.UUID] = set()
    for draft in drafts:
        segment = segments[draft["segment_id"]]
        start_ms, end_ms = quote_time(segment.words, draft["quote_start"], draft["quote_end"])
        if start_ms is None:
            start_ms, end_ms = segment.start_ms, segment.end_ms
        said_at = ctx.source.occurred_at + datetime.timedelta(milliseconds=start_ms or 0)
        facts[draft["id"]] = (draft["speaker_role"], said_at)
        statement_id = uuid.UUID(draft["id"])
        wanted.add(statement_id)
        fields = {
            "segment_id": segment.id,
            "speaker_role": draft["speaker_role"],
            "quote": draft["quote"],
            "quote_start_char": segment.start_char + draft["quote_start"],
            "quote_end_char": segment.start_char + draft["quote_end"],
            "start_ms": start_ms,
            "end_ms": end_ms,
            "text": draft["text"],
            "kind": draft["kind"],
            "said_at": said_at,
            "about_time_text": draft["about_time_text"],
            "about_from": _date(draft["about_from"]),
            "about_to": _date(draft["about_to"]),
            "confidence": draft["confidence"],
        }
        row = written.get(statement_id)
        if row is None:
            ctx.session.add(
                Statement(
                    id=statement_id,
                    user_id=ctx.user_id,
                    source_id=ctx.source.id,
                    run_id=run.id,
                    **fields,
                )
            )
        elif row.deleted_at is None:
            for name, value in fields.items():
                if getattr(row, name) != value:
                    setattr(row, name, value)
    for statement_id, row in written.items():
        if statement_id not in wanted and row.deleted_at is None:
            ctx.session.delete(row)
    ctx.session.flush()
    return facts


def _facts(
    evidence: list[dict[str, Any]], statements: dict[str, tuple[str, datetime.datetime]]
) -> list[EvidenceFact]:
    return [
        EvidenceFact(
            speaker_role=SpeakerRole(statements[e["statement_id"]][0]),
            basis=EvidenceBasis(e["basis"]),
            stance=EvidenceStance(e["stance"]),
            said_at=statements[e["statement_id"]][1],
            confidence=e.get("confidence"),
            life_area_weights=e.get("life_area_weights"),
        )
        for e in evidence
    ]


def _canonical(session: Session, node_id: uuid.UUID) -> uuid.UUID:
    """Follow a soft merge to the node that now stands for this one."""
    for _ in range(10):
        merged_into = session.scalar(select(Node.merged_into_id).where(Node.id == node_id))
        if merged_into is None:
            return node_id
        node_id = merged_into
    return node_id


def _same_name(session: Session, item: dict[str, Any]) -> uuid.UUID | None:
    """An active node of the same type with exactly this name, created since matching.

    Events and unsorted items are left alone: an event needs its date and people to agree.
    """
    if item["type"] in (NodeType.EVENT.value, NodeType.UNSORTED.value):
        return None
    return session.scalars(
        select(Node.id).where(
            Node.type == item["type"],
            Node.normalized_name == normalize_name(item["name"]),
            Node.state == RecordState.ACTIVE.value,
        )
    ).first()


def proposal_runs(session: Session, source: Source) -> tuple[Run, Run, list[dict[str, Any]]]:
    """The runs holding a source's statement drafts and its matched proposal, and the drafts.

    Test data has one import run holding both; extraction has a statements run and a
    concepts run. The drafts leave out statements the owner deleted since (rule 19).
    """
    if is_test_data(source):
        run = latest_run(session, source.id, Stage.IMPORT)
        assert run.raw_output is not None
        return run, run, kept_drafts(session, run.id, run.raw_output["statements"])
    # For a chat source these are the runs of its newest batch.
    concepts_run = latest_run(session, source.id, Stage.CONCEPTS)
    statements_run = latest_run(session, source.id, Stage.STATEMENTS, batch_of(concepts_run))
    assert statements_run.raw_output is not None and concepts_run.raw_output is not None
    drafts = kept_drafts(session, statements_run.id, statements_run.raw_output["statements"])
    return statements_run, concepts_run, drafts


def commit_stage(ctx: StageContext) -> Outcome:
    session = ctx.session
    statements_run, concepts_run, drafts = proposal_runs(session, ctx.source)
    assert concepts_run.raw_output is not None
    proposal: dict[str, Any] = concepts_run.raw_output["proposal"]

    # Committing the same proposal again replaces what the earlier commit wrote.
    already = session.scalar(
        all_rows(
            select(func.count()).select_from(Evidence).where(Evidence.run_id == concepts_run.id)
        )
    )
    if already:
        atlas_store.retract_run(session, concepts_run.id)
        concepts_run.status = "succeeded"

    # The owner's review decisions, if any: rejected items are left out, edits applied.
    # With review off, decisions from before a reprocess are carried forward here.
    carry_forward(session, ctx.source, concepts_run, drafts, proposal)
    applied = apply_rulings(
        drafts,
        proposal,
        rulings(session, concepts_run),
        lambda node_id: existing_node(session, node_id),
    )

    # Matching was done when the proposal was made. If the atlas has changed since, a node
    # this proposal reuses may be gone or deleted: match again against today's atlas.
    reused = [
        uuid.UUID(item["node_id"]) for item in applied.proposal["nodes"] if not item["is_new"]
    ]
    # A concept merged into another since then counts as gone as well (D-067): the
    # owner reviewed a proposal that named it, not the one it was folded into, and
    # that one may itself be deleted.
    present = set(
        session.scalars(
            select(Node.id).where(Node.id.in_(reused), Node.state != RecordState.MERGED.value)
        )
    )
    if len(present) != len(set(reused)):
        again = Stage.IMPORT if concepts_run is statements_run else Stage.CONCEPTS
        return Next(again, usage={REMATCH: 1})

    return write_proposal(
        ctx, statements_run, concepts_run, applied.drafts, applied.proposal, applied.rejected
    )


def write_proposal(
    ctx: StageContext,
    statements_run: Run,
    concepts_run: Run,
    drafts: list[dict[str, Any]],
    proposal: dict[str, Any],
    rejected: dict[str, int] | None = None,
) -> Outcome:
    """Insert validated statements and a matched proposal, then recompute and enforce the rules.

    Statements carry `statements_run`'s id; everything else carries `concepts_run`'s.
    """
    session = ctx.session
    areas = {area.key: area.id for area in session.scalars(select(LifeAreaRow))}
    # 1. Statements, new nodes, new relationships and evidence links.
    statements = insert_statements(ctx, statements_run, drafts)
    node_ids: dict[str, uuid.UUID] = {}
    touched_nodes: set[uuid.UUID] = set()
    for item in proposal["nodes"]:
        proposed_id = uuid.UUID(item["node_id"])
        # Another source may have created the same concept since matching: reuse it.
        twin = _same_name(session, item) if item["is_new"] and not item.get("as_new") else None
        if twin is not None:
            node_id = twin
        elif item["is_new"]:
            facts = _facts(item["evidence"], statements)
            # Enforced before anything is inserted, and again by a database constraint.
            rules.enforce_diagnosis_rule(item["type"], item["kind"], facts)
            computed = rules.compute(facts)
            session.add(
                Node(
                    id=proposed_id,
                    user_id=ctx.user_id,
                    type=item["type"],
                    name=item["name"],
                    normalized_name=normalize_name(item["name"]),
                    description=item["description"] or None,
                    kind=item["kind"],
                    attributes=item["attributes"],
                    noticed_by=computed.noticed_by,
                    status=computed.status.value,
                    schema_version=VOCABULARY_VERSION,
                    run_id=concepts_run.id,
                    # Set by the owner in the review window; never overwritten later.
                    owner_set=item.get("owner_set", []),
                    life_area_id=areas.get(item.get("life_area") or ""),
                )
            )
            node_id = proposed_id
        else:
            node_id = _canonical(session, proposed_id)
        is_new = item["is_new"] and twin is None
        node_ids[item["node_id"]] = node_id
        session.flush()

        known = set(
            session.scalars(select(NodeAlias.normalized_alias).where(NodeAlias.node_id == node_id))
        )
        for name in item["names"]:
            normalized = normalize_name(name)
            if normalized and normalized not in known:
                known.add(normalized)
                session.add(
                    NodeAlias(
                        user_id=ctx.user_id,
                        node_id=node_id,
                        alias=name,
                        normalized_alias=normalized,
                        run_id=concepts_run.id,
                    )
                )
        for link in item["evidence"]:
            session.add(_evidence(ctx, concepts_run, "node", node_id, link))
        if item["evidence"] or is_new:
            touched_nodes.add(node_id)

    touched_edges: set[uuid.UUID] = set()
    for item in proposal["edges"]:
        source, target = node_ids[item["from_node_id"]], node_ids[item["to_node_id"]]
        context = node_ids.get(item["context_event_id"]) if item["context_event_id"] else None
        if source == target:
            continue
        edge = session.scalars(
            select(Edge).where(
                Edge.type == item["type"],
                Edge.from_node_id == source,
                Edge.to_node_id == target,
                Edge.context_event_id.is_(None)
                if context is None
                else Edge.context_event_id == context,
                Edge.state != RecordState.MERGED.value,
            )
        ).first()
        if edge is None:
            edge = Edge(
                user_id=ctx.user_id,
                type=item["type"],
                from_node_id=source,
                to_node_id=target,
                context_event_id=context,
                attributes=item["attributes"],
                status="hypothesis",
                valid_from=_date(item["valid_from"]),
                valid_to=_date(item["valid_to"]),
                run_id=concepts_run.id,
            )
            session.add(edge)
            session.flush()
        for link in item["evidence"]:
            session.add(_evidence(ctx, concepts_run, "edge", edge.id, link))
        touched_edges.add(edge.id)

    for decision in proposal["decisions"]:
        matched = decision["matched_node_id"]
        session.add(
            ResolutionDecision(
                user_id=ctx.user_id,
                run_id=concepts_run.id,
                proposed={**decision["proposed"], "similarity": decision.get("similarity")},
                candidate_ids=[uuid.UUID(c) for c in decision["candidate_ids"]],
                decision=decision["decision"],
                matched_node_id=uuid.UUID(matched) if matched else None,
                reason=decision.get("reason"),
            )
        )
    session.flush()

    # 2 and 3. Recompute everything touched; a broken rule rolls the whole source back.
    atlas_store.recompute(session, touched_nodes, touched_edges, strict=True)
    # 4. The owner's edits and deletes on this source's items survive a reprocess.
    reapplied = reapply(session, ctx.source.id, {statements_run.id, concepts_run.id})
    # 5. The changes to the rest of the atlas that the owner approved in the review.
    changed = make_changes(session, proposal.get("changes", []), concepts_run.id)
    return Next(
        Stage.EMBED,
        usage={
            "statements": len(statements),
            "nodes": len(touched_nodes),
            "edges": len(touched_edges),
            **({"rejected": rejected} if rejected else {}),
            **({"reapplied": reapplied} if reapplied else {}),
            **({"changed": changed} if changed else {}),
        },
    )


def _evidence(
    ctx: StageContext, run: Run, kind: str, target_id: uuid.UUID, link: dict[str, Any]
) -> Evidence:
    return Evidence(
        user_id=ctx.user_id,
        statement_id=uuid.UUID(link["statement_id"]),
        target_kind=kind,
        target_id=target_id,
        stance=link["stance"],
        basis=link["basis"],
        confidence=link.get("confidence"),
        life_area_weights=link.get("life_area_weights"),
        run_id=run.id,
    )


def embed_stage(ctx: StageContext) -> Outcome:
    """Embed new statements (their restated text) and new nodes (name plus description)."""
    embedder = ctx.providers.embedder
    statements = list(
        ctx.session.scalars(
            select(Statement).where(
                Statement.source_id == ctx.source.id, Statement.embedding.is_(None)
            )
        )
    )
    nodes = list(
        ctx.session.scalars(
            select(Node).where(Node.embedding.is_(None), Node.state == RecordState.ACTIVE.value)
        )
    )
    embedded = embed_rows(embedder, statements, nodes)
    ctx.session.flush()
    return Next(Stage.PLACE, usage={"embedded": embedded}, model=embedder.model)


def statement_text(statement: Statement) -> str:
    """What a statement is embedded from: its restated text."""
    return statement.text


def node_text(node: Node) -> str:
    """What a node is embedded from: its name plus its description."""
    return f"{node.name}. {node.description or ''}".strip()


def embed_rows(embedder: Embedder, statements: list[Statement], nodes: list[Node]) -> int:
    """Embed the rows in batches and store each vector with its model and dimension."""
    texts = [statement_text(s) for s in statements] + [node_text(n) for n in nodes]
    vectors: list[list[float]] = []
    for start in range(0, len(texts), EMBED_BATCH):
        vectors += embedder.embed(texts[start : start + EMBED_BATCH])
    rows: list[Statement | Node] = [*statements, *nodes]
    for row, vector in zip(rows, vectors, strict=True):
        row.embedding = vector
        row.embedding_model = embedder.model
        row.embedding_dimension = len(vector)
    return len(vectors)
