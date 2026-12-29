"""Review before commit in the pipeline (M6R-T4). Invented fixtures only."""

import json
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.live import all_rows
from atlas.db.models import (
    Edge,
    Evidence,
    LifeArea,
    Node,
    NodeAlias,
    ResolutionDecision,
    ReviewDecision,
    Run,
    Source,
    Statement,
)
from atlas.db.session import user_session
from atlas.domain.text import normalize_name
from atlas.evaluation.fixtures import ingest, load_fixture
from atlas.pipeline import sources
from atlas.pipeline.commit import proposal_runs
from atlas.pipeline.review import resume_after_review, segment_starts
from atlas.providers.base import Providers
from atlas.review.fingerprints import node_fingerprint
from atlas.review.items import ItemKind, Verdict, edge_key, proposed_items
from tests.conftest import make_user, run_pipeline
from tests.test_extraction import use_oracle

ATLAS = (Statement, Node, Edge, Evidence)


def start(user_id: uuid.UUID, providers: Providers, name: str = "session_one") -> uuid.UUID:
    use_oracle(providers)
    with user_session(user_id) as session:
        source_id = ingest(session, user_id, load_fixture(name))
    run_pipeline(providers)
    return source_id


def written(session: Session, source_id: uuid.UUID) -> dict[str, int]:
    """Rows in layers 2 and 3 that came from this source."""
    runs = select(Run.id).where(Run.source_id == source_id)
    return {
        model.__tablename__: session.scalar(
            all_rows(select(func.count()).select_from(model).where(model.run_id.in_(runs)))
        )
        or 0
        for model in ATLAS
    }


def proposal(
    session: Session, source_id: uuid.UUID
) -> tuple[Run, list[dict[str, Any]], dict[str, Any]]:
    source = session.get(Source, source_id)
    assert source is not None
    _, run, drafts = proposal_runs(session, source)
    assert run.raw_output is not None
    return run, drafts, run.raw_output["proposal"]


def decide(
    session: Session,
    source_id: uuid.UUID,
    run: Run,
    kind: ItemKind,
    key: str,
    verdict: Verdict,
    payload: dict[str, Any] | None = None,
    *,
    as_new: bool = False,
) -> None:
    session.add(
        ReviewDecision(
            user_id=run.user_id,
            source_id=source_id,
            run_id=run.id,
            item_kind=kind.value,
            item_key=key,
            fingerprint=fingerprint_of(session, source_id, kind, key),
            verdict=verdict.value,
            reason="other" if verdict is Verdict.REJECTED else None,
            edited_payload=payload,
            as_new=as_new,
        )
    )


def fingerprint_of(session: Session, source_id: uuid.UUID, kind: ItemKind, key: str) -> str:
    _, drafts, held = proposal(session, source_id)
    items = proposed_items(source_id, drafts, held, segment_starts(session, source_id))
    return next(i.fingerprint for i in items if (i.kind, i.key) == (kind, key))


def commit(user_id: uuid.UUID, providers: Providers, source_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        source = session.get(Source, source_id)
        assert source is not None
        resume_after_review(session, source)
    run_pipeline(providers)


def status(user_id: uuid.UUID, source_id: uuid.UUID) -> str:
    with user_session(user_id) as session:
        source = session.get(Source, source_id)
        assert source is not None
        return source.status


def by_name(items: list[dict[str, Any]], name: str) -> dict[str, Any]:
    return next(item for item in items if item["name"] == name)


def test_with_review_on_nothing_reaches_the_atlas_before_commit(providers: Providers) -> None:
    user_id = make_user(review=True)
    source_id = start(user_id, providers)

    assert status(user_id, source_id) == "needs_review"
    with user_session(user_id) as session:
        assert written(session, source_id) == dict.fromkeys(
            ("statements", "nodes", "edges", "evidence"), 0
        )
        _, drafts, held = proposal(session, source_id)
        assert drafts and held["nodes"] and held["edges"]
        # Matching ran before the pause: each concept has its decision, and is new or not.
        assert held["decisions"] and all("is_new" in node for node in held["nodes"])


def test_committing_with_every_item_approved_writes_what_review_off_writes(
    providers: Providers,
) -> None:
    reviewed, unreviewed = make_user(review=True), make_user()
    reviewed_source = start(reviewed, providers)
    commit(reviewed, providers, reviewed_source)
    unreviewed_source = start(unreviewed, providers)

    assert status(reviewed, reviewed_source) == status(unreviewed, unreviewed_source) == "ready"
    with user_session(reviewed) as a, user_session(unreviewed) as b:
        assert written(a, reviewed_source) == written(b, unreviewed_source)
        query = select(Node.normalized_name).order_by(Node.normalized_name)
        assert a.scalars(query).all() == b.scalars(query).all()


def test_rejections_and_edits_are_applied_at_commit(providers: Providers) -> None:
    user_id = make_user(review=True)
    source_id = start(user_id, providers)
    with user_session(user_id) as session:
        run, drafts, held = proposal(session, source_id)
        shame, dread = by_name(held["nodes"], "shame"), by_name(held["nodes"], "dread")
        dread_edges = [
            e for e in held["edges"] if dread["node_id"] in (e["from_node_id"], e["to_node_id"])
        ]
        assert dread_edges
        decide(session, source_id, run, ItemKind.NODE, dread["node_id"], Verdict.REJECTED)
        decide(
            session,
            source_id,
            run,
            ItemKind.NODE,
            shame["node_id"],
            Verdict.EDITED,
            {"name": "a hot shame", "life_area": "family"},
        )
        dropped = drafts[0]
        decide(session, source_id, run, ItemKind.STATEMENT, dropped["id"], Verdict.REJECTED)
        edited = drafts[1]
        decide(
            session,
            source_id,
            run,
            ItemKind.STATEMENT,
            edited["id"],
            Verdict.EDITED,
            {"text": "Restated by the owner.", "kind": "reflection"},
        )
    commit(user_id, providers, source_id)

    assert status(user_id, source_id) == "ready"
    with user_session(user_id) as session:
        nodes = session.scalars(all_rows(select(Node))).all()
        evidence = session.scalars(all_rows(select(Evidence))).all()
        assert "dread" not in {n.normalized_name for n in nodes}
        node_ids = {n.id for n in nodes}
        for edge in session.scalars(all_rows(select(Edge))):
            assert {edge.from_node_id, edge.to_node_id} <= node_ids
        assert uuid.UUID(dread["node_id"]) not in {e.target_id for e in evidence}
        logged = session.scalars(select(ResolutionDecision)).all()
        assert not any(d.proposed["name"] == "dread" for d in logged)

        statements = {str(s.id): s for s in session.scalars(all_rows(select(Statement)))}
        assert dropped["id"] not in statements
        assert dropped["id"] not in {str(e.statement_id) for e in evidence}
        assert (statements[edited["id"]].text, statements[edited["id"]].kind) == (
            "Restated by the owner.",
            "reflection",
        )
        assert statements[edited["id"]].quote == edited["quote"]

        renamed = session.scalars(select(Node).where(Node.name == "a hot shame")).one()
        family = session.scalars(select(LifeArea.id).where(LifeArea.key == "family")).one()
        assert renamed.owner_set == ["life_area", "name"] and renamed.life_area_id == family
        aliases = set(
            session.scalars(
                select(NodeAlias.normalized_alias).where(NodeAlias.node_id == renamed.id)
            )
        )
        assert normalize_name("shame") in aliases


def test_a_rejected_relationship_and_a_match_split_off_as_new(providers: Providers) -> None:
    user_id = make_user(review=True)
    first = start(user_id, providers)
    commit(user_id, providers, first)
    second = start(user_id, providers, "session_two")
    with user_session(user_id) as session:
        run, _, held = proposal(session, second)
        joined = next(
            n for n in held["nodes"] if not n["is_new"] and n["evidence"] and n["name"] != "Me"
        )
        decide(
            session, second, run, ItemKind.NODE, joined["node_id"], Verdict.APPROVED, as_new=True
        )
        edge = held["edges"][0]
        decide(session, second, run, ItemKind.EDGE, edge_key(edge), Verdict.REJECTED)
        before = session.scalars(select(Node.id).where(Node.name == joined["name"])).all()
    commit(user_id, providers, second)

    with user_session(user_id) as session:
        twins = session.scalars(select(Node).where(Node.name == joined["name"])).all()
        assert len(twins) == len(before) + 1
        assert not session.scalars(
            select(Edge).where(
                Edge.type == edge["type"],
                Edge.from_node_id == uuid.UUID(edge["from_node_id"]),
                Edge.to_node_id == uuid.UUID(edge["to_node_id"]),
                Edge.run_id == run.id,
            )
        ).all()


def test_test_data_waits_for_review_too(providers: Providers) -> None:
    user_id = make_user(review=True)
    blob = json.dumps({"feeling": ["dread"], "person": [{"name": "Dana"}]}).encode()
    with user_session(user_id) as session:
        source = sources.create_test_data_source(
            session,
            user_id,
            providers.blobs,
            title="Invented test data",
            occurred_at="2026-01-05T09:00:00+00:00",
            payload=blob,
        )
        source_id = source.id
    run_pipeline(providers)
    assert status(user_id, source_id) == "needs_review"
    with user_session(user_id) as session:
        assert sum(written(session, source_id).values()) == 0
        run, _, held = proposal(session, source_id)
        dana = by_name(held["nodes"], "Dana")
        assert node_fingerprint("person", "dana") == node_fingerprint(dana["type"], dana["name"])
        decide(session, source_id, run, ItemKind.NODE, dana["node_id"], Verdict.REJECTED)
    commit(user_id, providers, source_id)

    assert status(user_id, source_id) == "ready"
    with user_session(user_id) as session:
        names = set(session.scalars(select(Node.normalized_name)))
        assert "dread" in names and "dana" not in names
