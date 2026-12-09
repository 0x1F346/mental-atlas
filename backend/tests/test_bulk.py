"""Bulk extraction through the batch interface (M16-T2). Fakes and invented data only."""

import dataclasses
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from atlas.db.models import Job, Run, Source, Statement, Trial
from atlas.db.session import user_session
from atlas.domain import costs
from atlas.evaluation.fixtures import ingest, load_fixture
from atlas.evaluation.oracle import oracle_handlers
from atlas.pipeline import bulk
from atlas.pipeline.handlers import HANDLERS
from atlas.pipeline.runner import drain
from atlas.pipeline.stages import Stage, StageError
from atlas.providers import metering
from atlas.providers.anthropic_model import AnthropicExtractionBatches
from atlas.providers.base import BatchAnswer, Providers, TextBlock, ToolCall
from atlas.providers.fakes import FakeExtractionBatches, FakeExtractionModel
from atlas.providers.metering import ProviderUse
from atlas.settings import get_settings
from tests.conftest import make_user, run_pipeline

API = "/api/v1"
FIXTURE = load_fixture("session_one")
ATLAS_TABLES = ("statements", "nodes", "node_aliases", "edges", "evidence")
TOOL = {"name": "record", "input_schema": {"type": "object", "properties": {}}}


def batches(providers: Providers) -> FakeExtractionBatches:
    fake = providers.batches
    assert isinstance(fake, FakeExtractionBatches)
    return fake


def start(providers: Providers, *, in_bulk: bool) -> tuple[uuid.UUID, uuid.UUID]:
    model = providers.extraction
    assert isinstance(model, FakeExtractionModel)
    model.handlers = oracle_handlers([FIXTURE])
    user_id = make_user()
    with user_session(user_id) as session:
        source_id = ingest(session, user_id, FIXTURE)
        source = session.get(Source, source_id)
        assert source is not None
        bulk.mark(source, in_bulk)
    return user_id, source_id


def work(providers: Providers, **settings: Any) -> None:
    """Run the queue with no wait between a batch and the next look at it."""
    changed = get_settings().model_copy(update={"batch_poll_seconds": 0.0, **settings})
    drain(HANDLERS, providers, changed, 200)


def counts(user_id: uuid.UUID) -> dict[str, int]:
    with user_session(user_id) as session:
        return {
            table: session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
            for table in ATLAS_TABLES
        }


def status(user_id: uuid.UUID, source_id: uuid.UUID) -> str:
    with user_session(user_id) as session:
        source = session.get(Source, source_id)
        assert source is not None
        return source.status


def test_a_bulk_source_reaches_the_same_atlas_as_a_direct_one(providers: Providers) -> None:
    direct_user, direct_source = start(providers, in_bulk=False)
    run_pipeline(providers)
    bulk_user, bulk_source = start(providers, in_bulk=True)
    work(providers)

    assert status(direct_user, direct_source) == status(bulk_user, bulk_source) == "ready"
    assert counts(bulk_user) == counts(direct_user)
    with user_session(direct_user) as session:
        direct_texts = sorted(session.scalars(select(Statement.text)))
    with user_session(bulk_user) as session:
        assert sorted(session.scalars(select(Statement.text))) == direct_texts
        # The answers kept between attempts are gone once a stage has finished.
        for run in session.scalars(select(Run).where(Run.source_id == bulk_source)):
            assert bulk.ANSWERS_KEY not in (run.raw_output or {})

    sent = batches(providers).submitted
    assert sent, "nothing went through the batch interface"
    purposes = {request.purpose for batch in sent for request in batch.values()}
    assert purposes <= bulk.BATCHED_PURPOSES and {"statements", "concepts"} <= purposes
    # Every window of the statements stage goes out in the first batch, not one each.
    assert {request.purpose for request in sent[0].values()} == {"statements"}
    for batch in sent:
        for key, request in batch.items():
            assert len(key) <= 64 and key.endswith(f"-{request.purpose}")


def test_a_source_not_marked_for_bulk_sends_no_batch(providers: Providers) -> None:
    start(providers, in_bulk=False)
    run_pipeline(providers)
    assert batches(providers).submitted == []


def test_a_batch_still_being_worked_on_is_waited_for(providers: Providers) -> None:
    user_id, source_id = start(providers, in_bulk=True)
    run_pipeline(providers)  # The usual wait between looks: the job is not ready again.

    assert status(user_id, source_id) == "extracting"
    with user_session(user_id) as session:
        job = session.scalars(select(Job).where(Job.source_id == source_id)).one()
        assert job.status == "queued" and job.attempts == 0 and job.error is None
        assert job.payload[bulk.PAYLOAD_KEY] == {"id": "fake-batch-1", "round": 1}
        run = session.scalars(select(Run).where(Run.source_id == source_id)).one()
        assert run.status == "running"
    assert len(batches(providers).submitted) == 1


def test_a_slow_batch_is_asked_about_again_without_being_sent_again(
    providers: Providers,
) -> None:
    batches(providers).polls = 3
    user_id, source_id = start(providers, in_bulk=True)
    work(providers)
    quick = len(batches(providers).submitted)
    assert status(user_id, source_id) == "ready"

    batches(providers).polls = 0
    other_user, other_source = start(providers, in_bulk=True)
    work(providers)
    assert status(other_user, other_source) == "ready"
    assert len(batches(providers).submitted) - quick == quick


def test_a_request_that_ran_out_of_time_is_asked_again(providers: Providers) -> None:
    batches(providers).fail = {"statements": BatchAnswer(error="batch_expired", retryable=True)}
    user_id, source_id = start(providers, in_bulk=True)
    work(providers)

    assert status(user_id, source_id) == "ready"
    sent = batches(providers).submitted
    assert {r.purpose for r in sent[0].values()} == {"statements"}
    assert {r.purpose for r in sent[1].values()} == {"statements"}
    assert len(sent[1]) == 1 and set(sent[1]) <= set(sent[0])


def test_a_request_the_provider_refuses_fails_the_stage_with_its_code(
    providers: Providers,
) -> None:
    batches(providers).fail = {"statements": BatchAnswer(error="model_refused")}
    user_id, source_id = start(providers, in_bulk=True)
    work(providers)

    assert status(user_id, source_id) == "failed"
    with user_session(user_id) as session:
        run = session.scalars(select(Run).where(Run.source_id == source_id)).one()
        assert run.status == "failed" and run.error == "model_refused"


def test_a_stage_that_keeps_asking_is_stopped(providers: Providers) -> None:
    user_id, source_id = start(providers, in_bulk=True)
    work(providers, batch_max_rounds=0)

    assert status(user_id, source_id) == "failed"
    with user_session(user_id) as session:
        run = session.scalars(select(Run).where(Run.source_id == source_id)).one()
        assert run.error == "batch_rounds_exceeded"
    assert batches(providers).submitted == []


def test_only_extraction_of_an_ordinary_source_is_bulk_work() -> None:
    marked = Source(kind="journal", metadata_={bulk.METADATA_KEY: True})
    chat = Source(kind="chat", metadata_={bulk.METADATA_KEY: True})
    plain = Source(kind="journal", metadata_={})
    assert bulk.applies(marked, Stage.STATEMENTS, None)
    assert bulk.applies(marked, Stage.CONCEPTS, None)
    assert not bulk.applies(marked, Stage.SPEAKERS, None)
    assert not bulk.applies(marked, Stage.COMMIT, None)
    assert not bulk.applies(marked, Stage.STATEMENTS, Trial())
    assert not bulk.applies(chat, Stage.STATEMENTS, None)
    assert not bulk.applies(plain, Stage.STATEMENTS, None)


def call(purpose: str = "statements", ask: str = "An invented question.") -> ToolCall:
    return ToolCall(
        "claude-sonnet-5-5",
        [TextBlock("instructions"), TextBlock("an invented transcript", cache=True)],
        [TextBlock(ask)],
        TOOL,
        purpose=purpose,
        effort="medium",
    )


def test_the_same_question_has_the_same_key_and_another_question_another() -> None:
    assert bulk.request_key(call()) == bulk.request_key(call())
    assert bulk.request_key(call()) != bulk.request_key(call(ask="Another invented question."))
    assert bulk.request_key(call()) != bulk.request_key(call(purpose="statements_repair"))


def test_small_calls_are_answered_directly_in_a_bulk_run() -> None:
    model = FakeExtractionModel({"match_decision": lambda _: {"same": True}})
    replay = bulk.Replay(model, {})
    assert replay.call(call(purpose="match_decision")).data == {"same": True}
    with pytest.raises(bulk.Pending) as waiting:
        bulk.call_all(replay, [call(), call(ask="Another invented question.")])
    assert len(waiting.value.requests) == 2 and len(model.calls) == 1


def test_the_api_takes_the_choice_and_shows_it(signed_in: TestClient, providers: Providers) -> None:
    body = {
        "kind": "journal",
        "title": "An invented entry",
        "occurred_at": "2026-03-02T18:00:00Z",
        "text": "I felt anxious before the meeting on Monday.",
    }
    created = signed_in.post(f"{API}/sources", json={**body, "bulk": True}).json()["source"]
    assert created["bulk"] is True
    other = signed_in.post(
        f"{API}/sources", json={**body, "text": "I slept well on Tuesday."}
    ).json()["source"]
    assert other["bulk"] is False
    work(providers)
    assert signed_in.get(f"{API}/sources/{created['id']}").json()["status"] == "ready"
    assert batches(providers).submitted


def test_a_batch_call_costs_half() -> None:
    prices = {"big": {"input": 2.0, "output": 10.0, "cache_read": 0.1, "cache_write": 2.5}}
    direct = ProviderUse(
        provider="p",
        model="big",
        purpose="x",
        input_tokens=1_000_000,
        output_tokens=100_000,
        cache_read_tokens=1_000_000,
        cache_write_tokens=1_000_000,
    )
    batched = dataclasses.replace(direct, batch=True)
    assert costs.call_cost(direct, prices) == pytest.approx(5.6)
    assert costs.call_cost(batched, prices) == pytest.approx(2.8)


# --- The Claude adapter against a stub client. No live call. ---


def answer(custom_id: str, kind: str, **more: Any) -> Any:
    return SimpleNamespace(custom_id=custom_id, result=SimpleNamespace(type=kind, **more))


def message(body: str, stop_reason: str = "end_turn") -> Any:
    return SimpleNamespace(
        model="claude-sonnet-5-5",
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="text", text=body)],
        usage=SimpleNamespace(
            input_tokens=10,
            output_tokens=5,
            cache_read_input_tokens=7,
            cache_creation_input_tokens=0,
        ),
    )


class StubBatches:
    def __init__(self, status: str = "ended", results: list[Any] | None = None) -> None:
        self.created: list[list[dict[str, Any]]] = []
        self._status, self._results = status, results or []

    def create(self, *, requests: list[dict[str, Any]]) -> Any:
        self.created.append(requests)
        return SimpleNamespace(id="msgbatch_invented", processing_status="in_progress")

    def retrieve(self, batch_id: str) -> Any:
        return SimpleNamespace(id=batch_id, processing_status=self._status)

    def results(self, batch_id: str) -> list[Any]:
        return self._results


def adapter(stub: StubBatches) -> AnthropicExtractionBatches:
    client = SimpleNamespace(messages=SimpleNamespace(batches=stub))
    return AnthropicExtractionBatches(None, client=client)


def test_a_batch_sends_each_call_as_the_direct_request_under_its_key() -> None:
    stub = StubBatches()
    request = call()
    key = bulk.request_key(request)
    assert adapter(stub).submit({key: request}) == "msgbatch_invented"

    (sent,) = stub.created[0]
    assert sent["custom_id"] == key
    params = sent["params"]
    assert params["model"] == "claude-sonnet-5-5"
    assert params["output_config"]["format"]["type"] == "json_schema"
    assert params["output_config"]["effort"] == "medium"
    assert params["system"][1]["cache_control"] == {"type": "ephemeral"}
    # A batch request can neither stream nor name a fallback model.
    assert not {"stream", "fallbacks", "betas"} & set(params)


def test_a_batch_that_has_not_ended_has_no_answers() -> None:
    assert adapter(StubBatches(status="in_progress")).fetch("msgbatch_invented") is None


def test_each_kind_of_batch_result_becomes_an_answer_or_a_code() -> None:
    error = SimpleNamespace(error=SimpleNamespace(type="invalid_request_error"))
    overloaded = SimpleNamespace(error=SimpleNamespace(type="overloaded_error"))
    stub = StubBatches(
        results=[
            answer("a-statements", "succeeded", message=message('{"statements": []}')),
            answer("b-statements", "succeeded", message=message("{}", stop_reason="refusal")),
            answer("c-concepts", "errored", error=error),
            answer("d-concepts", "errored", error=overloaded),
            answer("e-concepts", "expired"),
            answer("f-concepts", "canceled"),
        ]
    )
    with metering.collecting() as uses:
        answers = adapter(stub).fetch("msgbatch_invented")

    assert answers is not None
    good = answers["a-statements"].result
    assert good is not None and good.data == {"statements": []}
    assert answers["b-statements"] == BatchAnswer(error="model_refused")
    assert answers["c-concepts"] == BatchAnswer(error="model_rejected_request")
    assert answers["d-concepts"] == BatchAnswer(error="model_unavailable", retryable=True)
    assert answers["e-concepts"] == BatchAnswer(error="batch_expired", retryable=True)
    assert answers["f-concepts"] == BatchAnswer(error="batch_canceled", retryable=True)
    # What a batch used is recorded as batch use, the refused request included.
    assert [(use.purpose, use.batch, use.input_tokens) for use in uses] == [
        ("statements", True, 10),
        ("statements", True, 10),
    ]


def test_without_a_batch_interface_a_bulk_stage_fails_with_a_code() -> None:
    from atlas.providers.base import NoExtractionBatches

    with pytest.raises(StageError) as refused:
        NoExtractionBatches().submit({})
    assert refused.value.code == "batch_not_configured"
