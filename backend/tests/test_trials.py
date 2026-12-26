"""Trials: one source run with other models, compared, and one kept (M6F-T13).
Invented data only."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.db.live import with_trials
from atlas.db.models import Evidence, Job, Node, ProviderCall, Run, Statement, Trial
from atlas.db.session import user_session
from atlas.pipeline import trials
from atlas.pipeline.handlers import HANDLERS
from atlas.pipeline.runner import StageContext, drain
from atlas.pipeline.stages import Outcome, Stage, StageError
from atlas.providers.base import Providers
from atlas.settings import get_settings
from tests.conftest import run_pipeline

API = "/api/v1"
TEXT = (
    "I felt anxious before the meeting on Monday.\n\n"
    "My manager Dana said the project was late, and I thought I had failed."
)
OFF = {
    "therapy_session": "off",
    "voice_note": "off",
    "journal": "off",
    "archive": "off",
    "test_data": "off",
}
OPUS = {"statements": "claude-opus-5-5", "concepts": "claude-opus-5-5"}


def ready_source(client: TestClient, providers: Providers, review: bool = False) -> str:
    modes = dict.fromkeys(OFF, "always") if review else OFF
    assert client.put(f"{API}/settings", json={"review_modes": modes}).status_code == 200
    response = client.post(
        f"{API}/sources",
        json={
            "kind": "journal",
            "title": f"Entry {uuid.uuid4().hex[:6]}",
            "occurred_at": "2026-11-02T09:00:00Z",
            "text": TEXT + f" {uuid.uuid4().hex}",
        },
    )
    assert response.status_code == 201, response.text
    run_pipeline(providers)
    return str(response.json()["source"]["id"])


def start(client: TestClient, source_id: str, models: dict[str, str] | None = None) -> Any:
    response = client.post(
        f"{API}/sources/{source_id}/trials", json={"models": models or {}, "label": "a try"}
    )
    assert response.status_code == 201, response.text
    return response.json()


def atlas_counts(user_id: uuid.UUID) -> tuple[int, int, int]:
    with user_session(user_id) as session:
        return (
            session.scalar(select(func.count()).select_from(Statement)) or 0,
            session.scalar(select(func.count()).select_from(Node)) or 0,
            session.scalar(select(func.count()).select_from(Evidence)) or 0,
        )


def test_a_trial_writes_nothing_to_the_atlas_and_leaves_the_source_alone(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = ready_source(signed_in, providers)
    before = atlas_counts(account[0])
    stages_before = signed_in.get(f"{API}/sources/{source_id}").json()["stages"]

    queued = start(signed_in, source_id, OPUS)
    assert queued["status"] == "queued" and queued["models"]["concepts"] == "claude-opus-5-5"
    # A slot that was not chosen is recorded with the default it took.
    assert queued["models"]["match"] == get_settings().small_model
    assert run_pipeline(providers) == 2  # Statements, then concepts; no commit.

    assert atlas_counts(account[0]) == before
    source = signed_in.get(f"{API}/sources/{source_id}").json()
    assert source["status"] == "ready"
    # The source's own steps are the same runs as before: a trial's runs are not among them.
    assert [s["started_at"] for s in source["stages"]] == [s["started_at"] for s in stages_before]
    assert source["trial_spend"]["calls"] > 0
    assert source["total_spend"]["calls"] > source["trial_spend"]["calls"]

    (trial,) = signed_in.get(f"{API}/sources/{source_id}/trials").json()
    assert trial["status"] == "succeeded" and trial["label"] == "a try"
    assert [(s["stage"], s["model"]) for s in trial["stages"]] == [
        ("statements", "claude-opus-5-5"),
        ("concepts", "claude-opus-5-5"),
    ]
    assert trial["counts"]["statements"] > 0 and trial["counts"]["concepts"] > 0
    assert trial["spend"]["calls"] == source["trial_spend"]["calls"]
    with user_session(account[0]) as session:
        # Hidden from every ordinary read of runs; there only when asked for.
        assert (
            session.scalar(select(func.count()).select_from(Run).where(Run.trial_id.is_not(None)))
            == 0
        )
        hidden = session.scalar(
            with_trials(select(func.count()).select_from(Run).where(Run.trial_id.is_not(None)))
        )
        assert hidden == 2
        models = set(
            session.scalars(
                select(ProviderCall.model).where(
                    ProviderCall.purpose.in_(["statements", "concepts"])
                )
            )
        )
        assert models == {get_settings().extraction_model, "claude-opus-5-5"}


def test_a_trial_sees_the_atlas_without_this_sources_own_concepts(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = ready_source(signed_in, providers)
    with user_session(account[0]) as session:
        own = set(session.scalars(select(Node.id).where(Node.is_system.is_(False))))
        assert own
    start(signed_in, source_id)
    run_pipeline(providers)
    with user_session(account[0]) as session:
        (trial,) = session.scalars(select(Trial)).all()
        runs = trials.runs_of(session, [trial.id])[trial.id]
        proposal = runs[-1].raw_output["proposal"]  # type: ignore[index]
        reused = {uuid.UUID(n["node_id"]) for n in proposal["nodes"] if not n["is_new"]}
        # Nothing it found was matched to what the source itself put in the atlas.
        assert not reused & own
    (listed,) = signed_in.get(f"{API}/sources/{source_id}/trials").json()
    assert listed["counts"]["new_concepts"] >= len(own) - 1


def test_two_trials_are_compared(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = ready_source(signed_in, providers)
    first, second = start(signed_in, source_id), start(signed_in, source_id, OPUS)
    run_pipeline(providers)
    found = signed_in.get(
        f"{API}/trials/compare", params={"first": first["id"], "second": second["id"]}
    ).json()
    # The fakes answer every model alike, so the two trials found the same things.
    assert found["statements"]["both"] == found["first"]["counts"]["statements"] > 0
    assert found["statements"]["only_first"] == found["statements"]["only_second"] == []
    assert found["concepts"]["both"] == found["first"]["counts"]["concepts"] > 0
    assert found["second"]["models"]["concepts"] == "claude-opus-5-5"


def test_what_only_one_trial_found_is_listed() -> None:
    def run(kind: str, output: dict[str, Any]) -> Run:
        return Run(kind=kind, status="succeeded", raw_output=output, pipeline_version=1)

    def statement(segment: str, start: int, end: int, text: str) -> dict[str, Any]:
        return {
            "segment_id": segment, "quote_start": start, "quote_end": end,
            "text": text, "quote": text, "kind": "feeling",
        }  # fmt: skip

    def concept(name: str, node_id: str | None = None, kind: str = "feeling") -> dict[str, Any]:
        return {
            "node_id": node_id or name, "is_new": node_id is None, "type": kind, "name": name,
            "description": "", "names": [name], "evidence": [{"statement_id": "s"}],
        }  # fmt: skip

    first = [
        run(
            "statements",
            {"statements": [statement("a", 0, 20, "one"), statement("b", 0, 9, "two")]},
        ),
        run(
            "concepts", {"proposal": {"nodes": [concept("Dread"), concept("Dana", "n1", "person")]}}
        ),
    ]
    second = [
        # The same quote cut a little differently is the same statement.
        run(
            "statements",
            {"statements": [statement("a", 2, 20, "one"), statement("c", 0, 5, "three")]},
        ),
        run(
            "concepts",
            {
                "proposal": {
                    "nodes": [concept("dread"), concept("Shame"), concept("D.", "n1", "person")]
                }
            },
        ),
    ]
    found = trials.compare(first, second)
    assert found["statements"]["both"] == 1
    assert [s["text"] for s in found["statements"]["only_first"]] == ["two"]
    assert [s["text"] for s in found["statements"]["only_second"]] == ["three"]
    # Same type and name, or the same existing concept, is the same concept.
    assert found["concepts"]["both"] == 2
    assert found["concepts"]["only_first"] == []
    assert [c["name"] for c in found["concepts"]["only_second"]] == ["Shame"]


def test_a_trial_becomes_the_sources_result_without_extracting_again(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = ready_source(signed_in, providers)
    trial = start(signed_in, source_id, OPUS)
    run_pipeline(providers)
    with user_session(account[0]) as session:
        calls_before = session.scalar(select(func.count()).select_from(ProviderCall))
        statements_before = set(session.scalars(select(Statement.id)))

    promoted = signed_in.post(f"{API}/trials/{trial['id']}/promote")
    assert promoted.status_code == 200, promoted.text
    assert promoted.json()["models"]["concepts"] == "claude-opus-5-5"
    run_pipeline(providers)

    source = signed_in.get(f"{API}/sources/{source_id}").json()
    assert source["status"] == "ready"
    stages = {s["stage"]: s for s in source["stages"]}
    assert stages["statements"]["model"] == stages["concepts"]["model"] == "claude-opus-5-5"
    with user_session(account[0]) as session:
        # Nothing was extracted again: commit, embed and place only. What the source now
        # says is new to the atlas, so it is asked about afresh (D-148).
        purposes = set(
            session.scalars(
                select(ProviderCall.purpose).order_by(ProviderCall.created_at).offset(calls_before)
            )
        )
        assert purposes <= {"embed", "questions"}
        # The atlas now holds the trial's statements, not the earlier run's.
        now = set(session.scalars(select(Statement.id)))
        assert now and not now & statements_before
        assert session.scalar(
            select(func.count()).select_from(Node).where(Node.is_system.is_(False))
        )
        copied = session.scalars(
            select(Run).where(Run.kind == "concepts", Run.status == "succeeded")
        ).one()
        assert copied.usage is not None and copied.usage["from_trial"] == trial["id"]
    (kept,) = signed_in.get(f"{API}/sources/{source_id}/trials").json()
    assert kept["status"] == "promoted" and kept["counts"]["statements"] > 0
    # A trial is used once.
    again = signed_in.post(f"{API}/trials/{trial['id']}/promote")
    assert again.status_code == 409 and again.json()["error"]["code"] == "trial_not_finished"


def test_with_review_on_a_promoted_trial_waits_for_the_owner(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = ready_source(signed_in, providers, review=True)
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "needs_review"
    trial = start(signed_in, source_id)
    run_pipeline(providers)
    assert signed_in.post(f"{API}/trials/{trial['id']}/promote").status_code == 200
    assert run_pipeline(providers) == 0
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "needs_review"
    assert atlas_counts(account[0])[0] == 0  # Nothing reaches the atlas before the commit.
    window = signed_in.get(f"{API}/sources/{source_id}/review")
    assert window.status_code == 200
    # The owner's commit takes the trial's result into the atlas.
    signed_in.post(f"{API}/sources/{source_id}/review/bulk", json={"group": "all"})
    committed = signed_in.post(f"{API}/sources/{source_id}/review/commit")
    assert committed.status_code == 200, committed.text
    run_pipeline(providers)
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "ready"
    assert atlas_counts(account[0])[0] > 0


def test_extracting_again_leaves_a_trial_alone_and_retracting_the_source_removes_it(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = ready_source(signed_in, providers)
    trial = start(signed_in, source_id)
    # Asked for while the trial is still queued: the trial's job is not cancelled.
    again = signed_in.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "statements"})
    assert again.status_code == 200
    run_pipeline(providers)
    (listed,) = signed_in.get(f"{API}/sources/{source_id}/trials").json()
    assert listed["id"] == trial["id"] and listed["status"] == "succeeded"
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "ready"

    assert signed_in.delete(f"{API}/sources/{source_id}").status_code == 204
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(Trial)) == 0
        # No run of the source is left. A run of an analysis job belongs to no source.
        of_sources = select(func.count()).select_from(Run).where(Run.source_id.is_not(None))
        assert session.scalar(with_trials(of_sources)) == 0


def test_a_failed_trial_fails_itself_and_not_its_source(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = ready_source(signed_in, providers)
    start(signed_in, source_id)

    def refuse(ctx: StageContext) -> Outcome:
        raise StageError("model_refused")

    drain({**HANDLERS, Stage.STATEMENTS: refuse}, providers, get_settings())
    (trial,) = signed_in.get(f"{API}/sources/{source_id}/trials").json()
    assert (trial["status"], trial["error"]) == ("failed", "model_refused")
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "ready"
    assert signed_in.post(f"{API}/trials/{trial['id']}/promote").status_code == 409

    assert signed_in.delete(f"{API}/trials/{trial['id']}").status_code == 204
    assert signed_in.get(f"{API}/sources/{source_id}/trials").json() == []
    with user_session(account[0]) as session:
        assert (
            session.scalar(
                with_trials(select(func.count()).select_from(Run).where(Run.trial_id.is_not(None)))
            )
            == 0
        )
        assert (
            session.scalar(select(func.count()).select_from(Job).where(Job.status == "queued")) == 0
        )


def test_a_trials_cost_is_estimated_from_the_last_run(
    signed_in: TestClient, providers: Providers
) -> None:
    source_id = ready_source(signed_in, providers)
    url = f"{API}/sources/{source_id}/trials/estimate"
    cheap = signed_in.post(
        url, json={"models": {"statements": "claude-haiku-5-5", "concepts": "claude-haiku-5-5"}}
    ).json()
    dear = signed_in.post(
        url, json={"models": {"statements": "claude-fable-5-2", "concepts": "claude-fable-5-2"}}
    ).json()
    assert 0 < cheap["cost_usd"] < dear["cost_usd"]
    refused = signed_in.post(url, json={"models": {"concepts": "an-invented-model"}})
    assert refused.status_code == 422


def test_trials_are_refused_where_they_make_no_sense(signed_in: TestClient) -> None:
    created = signed_in.post(
        f"{API}/sources",
        json={
            "kind": "therapy_session",
            "title": "A recording",
            "occurred_at": "2026-11-02T09:00:00Z",
            "content_type": "audio/mpeg",
        },
    ).json()["source"]
    refused = signed_in.post(f"{API}/sources/{created['id']}/trials", json={})
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "no_transcript"
    assert signed_in.get(f"{API}/trials/{uuid.uuid4()}/promote").status_code in (404, 405)
