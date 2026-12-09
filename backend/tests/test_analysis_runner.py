"""The analysis job runner (M17-T1). Invented data only."""

import ast
import datetime
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from atlas.analysis import kinds, runner
from atlas.analysis.base import AnalysisContext, Result
from atlas.db import atlas_store
from atlas.db.live import with_derived
from atlas.db.models import Edge, Evidence, Job, Node, Run, Statement
from atlas.db.session import user_session
from atlas.graph.store import load_graph
from atlas.pipeline import queue
from atlas.providers.base import Providers
from atlas.settings import get_settings
from tests.conftest import run_pipeline
from tests.support import Builder, build_first_session, build_second_session
from tests.test_test_data import EXAMPLE, upload

ATLAS = Path(__file__).resolve().parents[1] / "atlas"
NOW = datetime.datetime(2026, 3, 1, tzinfo=datetime.UTC)

# The only modules that may read what the analysis jobs wrote, and why.
ALLOWED_WITH_DERIVED = {
    "db/live.py": "defines it",
    "db/atlas_store.py": "removes derived items with the concepts they cite",
    "analysis/derived.py": "writes and reads the analysis jobs' own output",
    "export/archive.py": "the full export holds everything, derived items included",
}


class Counting:
    """A stand-in job: it writes one blind spot for the first concept it sees and
    removes what its earlier run wrote."""

    def __init__(self) -> None:
        self.seen: list[int] = []
        self.fail = False

    def __call__(self, ctx: AnalysisContext) -> Result:
        if self.fail:
            raise RuntimeError("invented failure")
        nodes = [node for node in ctx.graph.nodes() if not node.is_self]
        self.seen.append(len(nodes))
        earlier = ctx.session.scalars(
            with_derived(select(Node).where(Node.type == "blind_spot"))
        ).all()
        for row in earlier:
            ctx.session.delete(row)
        ctx.session.flush()
        for node in nodes[:1]:
            ctx.session.add(derived_node(ctx.user_id, ctx.run.id, node.name))
        return Result(counts={"written": min(len(nodes), 1)})


def derived_node(user_id: uuid.UUID, run_id: uuid.UUID | None, name: str) -> Node:
    return Node(
        user_id=user_id,
        type="blind_spot",
        name=name,
        normalized_name=name,
        status="hypothesis",
        noticed_by=["ai"],
        schema_version=1,
        run_id=run_id,
    )


@pytest.fixture
def counting(monkeypatch: pytest.MonkeyPatch) -> Counting:
    job = Counting()
    monkeypatch.setattr(kinds, "KINDS", {"counting": job})
    monkeypatch.setattr(runner, "KINDS", kinds.KINDS)
    return job


def analysis_runs(session: Session) -> list[Run]:
    return list(session.scalars(select(Run).where(Run.kind.like("analysis.%"))))


def test_a_commit_queues_the_analysis_jobs_and_the_worker_runs_them(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers, counting: Counting
) -> None:
    upload(signed_in, EXAMPLE)
    run_pipeline(providers)
    assert len(counting.seen) == 1 and counting.seen[0] > 5
    with user_session(account[0]) as session:
        (run,) = analysis_runs(session)
        assert (run.kind, run.source_id, run.status) == ("analysis.counting", None, "succeeded")
        assert run.usage == {"written": 1} and run.finished_at is not None
        (job,) = session.scalars(select(Job).where(Job.stage == queue.ITEM_STAGE)).all()
        assert job.status == "succeeded" and job.payload["kind"] == "counting"
        # What the job wrote carries its run, and is not part of the graph.
        (spot,) = session.scalars(with_derived(select(Node).where(Node.type == "blind_spot")))
        assert spot.run_id == run.id


def test_running_a_job_again_replaces_its_output_and_keeps_one_run(
    db: Session, user_id: uuid.UUID, providers: Providers, counting: Counting
) -> None:
    build_first_session(Builder(db, user_id))
    settings = get_settings()
    first = runner.run(db, user_id, "counting", providers, settings).id
    counts = _counts(db)
    second = runner.run(db, user_id, "counting", providers, settings).id
    assert first != second
    assert [run.id for run in analysis_runs(db)] == [second]
    assert _counts(db) == counts
    (spot,) = db.scalars(with_derived(select(Node).where(Node.type == "blind_spot")))
    assert spot.run_id == second


def _counts(session: Session) -> dict[str, int]:
    return {
        "runs": session.scalar(select(func.count()).select_from(Run)) or 0,
        "nodes": session.scalar(with_derived(select(func.count()).select_from(Node))) or 0,
        "edges": session.scalar(with_derived(select(func.count()).select_from(Edge))) or 0,
    }


def test_several_commits_leave_one_waiting_job_of_a_kind(
    db: Session, user_id: uuid.UUID, counting: Counting
) -> None:
    assert runner.enqueue(db, user_id, get_settings()) == 1
    assert runner.enqueue(db, user_id, get_settings()) == 0
    off = get_settings().model_copy(update={"analysis_jobs": False})
    assert runner.enqueue(db, user_id, off) == 0
    waiting = db.scalars(select(Job).where(Job.status == "queued")).all()
    assert [job.payload for job in waiting] == [{"action": "analyse", "kind": "counting"}]


def test_a_change_by_the_owner_queues_the_jobs_again(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers, counting: Counting
) -> None:
    upload(signed_in, EXAMPLE)
    run_pipeline(providers)
    with user_session(account[0]) as session:
        queue.enqueue_item(session, account[0], {"action": queue.REFRESH})
    run_pipeline(providers)
    assert len(counting.seen) == 2
    with user_session(account[0]) as session:
        assert len(analysis_runs(session)) == 1


def test_a_job_that_fails_leaves_the_earlier_output_in_place(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers, counting: Counting
) -> None:
    upload(signed_in, EXAMPLE)
    run_pipeline(providers)
    with user_session(account[0]) as session:
        (before,) = [run.id for run in analysis_runs(session)]
        runner.enqueue(session, account[0], get_settings())
    counting.fail = True
    run_pipeline(providers)
    with user_session(account[0]) as session:
        assert [run.id for run in analysis_runs(session)] == [before]
        (spot,) = session.scalars(with_derived(select(Node).where(Node.type == "blind_spot")))
        assert spot.run_id == before
        job = session.scalars(select(Job).order_by(Job.id.desc())).first()
        assert job is not None and job.error == "unexpected_error"


def test_a_job_of_an_unknown_kind_fails_and_is_not_tried_again(
    user_id: uuid.UUID, providers: Providers, counting: Counting
) -> None:
    with user_session(user_id) as session:
        job_id = queue.enqueue_item(session, user_id, {"action": "analyse", "kind": "nothing"}).id
    assert run_pipeline(providers) == 1
    with user_session(user_id) as session:
        job = session.get(Job, job_id)
        assert job is not None and (job.status, job.error) == ("failed", "analysis_unknown")


def test_a_job_reads_the_graph_with_its_evidence_and_never_a_deleted_row(
    db: Session, user_id: uuid.UUID
) -> None:
    builder = Builder(db, user_id)
    build_first_session(builder)
    second = build_second_session(builder)
    dread, belief = builder.nodes["dread"], builder.nodes["I will be found out"]
    graph = load_graph(db, with_evidence=True)
    assert len(graph.sources(dread.id)) == 2 and len(graph.evidence(dread.id)) == 2
    assert {e.speaker_role for e in graph.evidence(belief.id)} == {"self", "therapist"}
    assert not load_graph(db).evidence(dread.id)

    # The second source's statement about the feeling is deleted by the owner.
    again = db.scalars(
        select(Statement.id).where(Statement.source_id == second.source.id).order_by(Statement.id)
    ).first()
    for model, column in ((Statement, Statement.id), (Evidence, Evidence.statement_id)):
        db.execute(update(model).where(column == again).values(deleted_at=NOW))
    db.expire_all()
    graph = load_graph(db, with_evidence=True)
    assert len(graph.sources(dread.id)) == 1 and len(graph.evidence(dread.id)) == 1


def test_what_a_job_writes_is_in_no_ordinary_read(db: Session, user_id: uuid.UUID) -> None:
    builder = Builder(db, user_id)
    build_first_session(builder)
    dread = builder.nodes["dread"]
    spot = derived_node(user_id, None, "dread")
    db.add(spot)
    db.flush()
    link = Edge(
        user_id=user_id, type="CONCERNS", from_node_id=spot.id, to_node_id=dread.id,
        status="hypothesis",
    )  # fmt: skip
    db.add(link)
    db.flush()
    spot_id, link_id = spot.id, link.id
    db.expunge_all()

    assert db.get(Node, spot_id) is None and db.get(Edge, link_id) is None
    assert "blind_spot" not in set(db.scalars(select(Node.type)))
    assert "CONCERNS" not in set(db.scalars(select(Edge.type)))
    graph = load_graph(db, include_unsorted=True)
    assert graph.node(spot_id) is None and graph.edge(link_id) is None
    assert all(n.edge.type != "CONCERNS" for n in graph.neighbours(dread.id))
    # Marked, it is there.
    assert db.scalars(with_derived(select(Node.id).where(Node.id == spot_id))).one() == spot_id
    assert db.scalars(with_derived(select(Edge.id).where(Edge.id == link_id))).one() == link_id


def test_retracting_a_source_takes_what_was_derived_from_its_concepts(
    db: Session, user_id: uuid.UUID
) -> None:
    builder = Builder(db, user_id)
    first = build_first_session(builder)
    quiet = builder.nodes["going quiet"]
    spot = derived_node(user_id, None, "going quiet")
    db.add(spot)
    db.flush()
    db.add(
        Edge(
            user_id=user_id,
            type="CONCERNS",
            from_node_id=spot.id,
            to_node_id=quiet.id,
            status="hypothesis",
        )
    )
    db.flush()
    atlas_store.retract_source(db, first.source.id)
    assert not db.scalars(with_derived(select(Node.id).where(Node.type == "blind_spot"))).all()
    assert not db.scalars(with_derived(select(Edge.id).where(Edge.type == "CONCERNS"))).all()


def test_only_listed_modules_read_derived_rows() -> None:
    using = set()
    for path in sorted(ATLAS.rglob("*.py")):
        if "generated" in path.parts:
            continue
        name, source = str(path.relative_to(ATLAS)), path.read_text()
        for call in ast.walk(ast.parse(source)):
            if isinstance(call, ast.Call) and getattr(call.func, "id", None) == "with_derived":
                using.add(name)
        assert "atlas_include_derived" not in source or name == "db/live.py", name
        assert "INCLUDE_DERIVED" not in source or name == "db/live.py", name
    assert using <= set(ALLOWED_WITH_DERIVED), using - set(ALLOWED_WITH_DERIVED)
