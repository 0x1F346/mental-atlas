"""The shared live-rows filter (design rule 19). Invented data only."""

import ast
import datetime
import re
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from atlas.db import atlas_store
from atlas.db.live import all_rows
from atlas.db.models import Edge, Evidence, Node, Statement
from atlas.db.session import user_session
from atlas.evaluation.fixtures import ingest, load_fixture
from atlas.graph.store import load_graph
from atlas.pipeline.concepts import load_existing
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.support import Builder, build_first_session
from tests.test_extraction import use_oracle

API = "/api/v1"
ATLAS = Path(__file__).resolve().parents[1] / "atlas"
NOW = datetime.datetime(2026, 3, 1, tzinfo=datetime.UTC)

# The only modules that may read soft-deleted rows, and why.
ALLOWED_ALL_ROWS = {
    "db/live.py": "defines it",
    "db/atlas_store.py": "exact retraction removes deleted rows too (rule 3)",
    "pipeline/commit.py": "checks whether a run already wrote its rows, deleted ones included",
    "review/edits.py": "restores, lists and purges deleted items; re-applies deletes",
    "api/routes/items.py": "names the deleted items in the deleted list",
    "export/archive.py": "the full export holds everything, deleted rows included (plan v2 6A)",
}


def soft_delete(
    session: Session, model: type[Statement | Node | Edge | Evidence], ids: set[uuid.UUID]
) -> None:
    session.execute(
        update(model).where(model.id.in_(ids)).values(deleted_at=NOW, deleted_reason="other")
    )
    session.expire_all()


def test_every_read_skips_deleted_rows_unless_marked(db: Session, user_id: uuid.UUID) -> None:
    s = build_first_session(Builder(db, user_id))
    quiet = db.scalars(select(Node).where(Node.name == "going quiet")).one()
    led_to = db.scalars(select(Edge).where(Edge.type == "LED_TO")).one()
    soft_delete(db, Node, {quiet.id})
    soft_delete(db, Edge, {led_to.id})
    observed = db.scalars(select(Statement).where(Statement.speaker_role == "therapist")).one()
    soft_delete(db, Statement, {observed.id})
    links = set(db.scalars(select(Evidence.id).where(Evidence.statement_id == observed.id)))
    soft_delete(db, Evidence, links)
    assert links and not db.scalars(select(Evidence).where(Evidence.id.in_(links))).all()

    names = set(db.scalars(select(Node.name)))
    assert "going quiet" not in names and "dread" in names
    assert db.scalar(select(func.count()).select_from(Edge)) == 2
    assert db.scalar(select(func.count()).select_from(Statement)) == 2
    joined = db.execute(
        select(Evidence.id, Statement.speaker_role).join(
            Statement, Statement.id == Evidence.statement_id
        )
    ).all()
    assert all(role == "self" for _, role in joined)
    in_subquery = db.scalars(
        select(Evidence.id).where(
            Evidence.statement_id.in_(select(Statement.id).where(Statement.run_id == s.run.id))
        )
    ).all()
    assert not set(in_subquery) & links
    quiet_id = quiet.id
    db.expunge_all()
    assert db.get(Node, quiet_id) is None

    assert db.scalar(all_rows(select(func.count()).select_from(Statement))) == 3
    assert "going quiet" in set(db.scalars(all_rows(select(Node.name))))


def test_graph_store_matching_and_recompute_skip_deleted_rows(
    db: Session, user_id: uuid.UUID
) -> None:
    build_first_session(Builder(db, user_id))
    quiet = db.scalars(select(Node).where(Node.name == "going quiet")).one()
    belief = db.scalars(select(Node).where(Node.name == "I will be found out")).one()
    assert (belief.status, belief.evidence_count) == ("observed", 2)

    soft_delete(db, Node, {quiet.id})
    soft_delete(db, Edge, set(db.scalars(select(Edge.id).where(Edge.type == "LED_TO"))))
    graph = load_graph(db)
    assert quiet.id not in {n.id for n in graph.nodes()}
    assert {e.type for e in graph.edges()} == {"OCCURRED_IN", "INVOLVES"}
    assert str(quiet.id) not in load_existing(db)

    # The therapist's explicit observation is deleted: only the implied link is left.
    observed = db.scalars(select(Statement).where(Statement.speaker_role == "therapist")).one()
    soft_delete(
        db,
        Evidence,
        set(db.scalars(select(Evidence.id).where(Evidence.statement_id == observed.id))),
    )
    atlas_store.recompute(db, [belief.id])
    db.refresh(belief)
    assert (belief.status, belief.evidence_count, belief.noticed_by) == ("hypothesis", 1, ["ai"])


def test_retraction_still_removes_deleted_rows(db: Session, user_id: uuid.UUID) -> None:
    s = build_first_session(Builder(db, user_id))
    soft_delete(db, Node, set(db.scalars(select(Node.id).where(Node.name == "dread"))))
    soft_delete(db, Statement, set(db.scalars(select(Statement.id).limit(1))))
    soft_delete(db, Evidence, set(db.scalars(select(Evidence.id).limit(2))))

    atlas_store.retract_run(db, s.run.id)

    for model in (Statement, Node, Edge, Evidence):
        left = db.scalar(
            all_rows(select(func.count()).select_from(model).where(model.run_id == s.run.id))
        )
        assert left == 0, model.__tablename__


def test_map_and_evidence_routes_skip_deleted_rows(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    use_oracle(providers)
    with user_session(account[0]) as session:
        ingest(session, account[0], load_fixture("session_one"))
    run_pipeline(providers)
    landmarks = signed_in.get(f"{API}/map").json()["landmarks"]
    dread = next(m for m in landmarks if m["evidence_count"] >= 2 and not m["is_self"])
    items = signed_in.get(f"{API}/nodes/{dread['id']}/evidence").json()["items"]
    assert len(items) == dread["evidence_count"]

    with user_session(account[0]) as session:
        soft_delete(session, Evidence, {uuid.UUID(items[0]["id"])})
    after = signed_in.get(f"{API}/nodes/{dread['id']}/evidence").json()["items"]
    assert [i["id"] for i in after] == [i["id"] for i in items[1:]]

    with user_session(account[0]) as session:
        soft_delete(session, Node, {uuid.UUID(dread["id"])})
    names = {m["name"] for m in signed_in.get(f"{API}/map").json()["landmarks"]}
    assert dread["name"] not in names and "Me" in names
    assert signed_in.get(f"{API}/nodes/{dread['id']}").status_code == 404
    assert signed_in.get(f"{API}/nodes/{dread['id']}/evidence").status_code == 404


def _modules() -> list[tuple[str, str]]:
    return [
        (str(path.relative_to(ATLAS)), path.read_text())
        for path in sorted(ATLAS.rglob("*.py"))
        if "generated" not in path.parts
    ]


def test_only_listed_modules_read_deleted_rows() -> None:
    using = set()
    for name, source in _modules():
        tree = ast.parse(source)
        for call in ast.walk(tree):
            if isinstance(call, ast.Call) and getattr(call.func, "id", None) == "all_rows":
                using.add(name)
            if (
                isinstance(call, ast.Call)
                and getattr(call.func, "attr", None) == "execution_options"
            ):
                assert "INCLUDE_DELETED" not in ast.unparse(call) or name == "db/live.py", name
        assert "atlas_include_deleted" not in source or name == "db/live.py", name
    assert using <= set(ALLOWED_ALL_ROWS), using - set(ALLOWED_ALL_ROWS)


def test_no_raw_sql_reads_the_soft_deleted_tables() -> None:
    tables = re.compile(r"\b(FROM|JOIN|UPDATE|INTO)\s+(statements|nodes|edges|evidence)\b", re.I)
    for name, source in _modules():
        for call in ast.walk(ast.parse(source)):
            if isinstance(call, ast.Call) and getattr(call.func, "id", None) == "text":
                assert not tables.search(ast.unparse(call)), name
