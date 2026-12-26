"""M6F-T1: every provider call is recorded with counts only, and a source shows its cost."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import ProviderCall, Run
from atlas.db.session import user_session
from atlas.domain import costs
from atlas.pipeline.stages import Stage, StageError
from atlas.providers import metering
from atlas.providers.base import Providers, ToolCall
from atlas.providers.metering import ProviderUse
from tests.conftest import run_pipeline
from tests.test_sources_api import API, create_text

PRICES: costs.Prices = {
    "big": {"input": 2.0, "output": 10.0, "cache_read": 0.1, "cache_write": 2.5},
    "ears": {"audio_hour": 0.2, "key_terms_hour": 0.05},
}


def test_cost_of_a_call_uses_every_count() -> None:
    use = ProviderUse(
        provider="p",
        model="big",
        purpose="x",
        input_tokens=1_000_000,
        output_tokens=100_000,
        cache_read_tokens=1_000_000,
        cache_write_tokens=1_000_000,
    )
    assert costs.call_cost(use, PRICES) == pytest.approx(2.0 + 1.0 + 0.1 + 2.5)


def test_audio_is_priced_by_the_hour_with_the_key_term_extra() -> None:
    plain = ProviderUse(provider="p", model="ears", purpose="transcribe", audio_ms=1_800_000)
    with_terms = ProviderUse(
        provider="p", model="ears", purpose="transcribe", audio_ms=1_800_000, key_terms=True
    )
    assert costs.call_cost(plain, PRICES) == pytest.approx(0.10)
    assert costs.call_cost(with_terms, PRICES) == pytest.approx(0.125)


def test_a_model_without_a_price_is_unpriced_not_free() -> None:
    spend = costs.total(
        [
            ProviderUse(provider="p", model="big", purpose="x", input_tokens=500_000),
            ProviderUse(provider="p", model="unknown", purpose="x", input_tokens=500_000),
        ],
        PRICES,
    )
    assert spend.calls == 2
    assert spend.unpriced_calls == 1
    assert spend.cost_usd == pytest.approx(1.0)
    assert spend.input_tokens == 1_000_000


def test_the_fakes_cost_nothing_whatever_model_they_are_given() -> None:
    use = ProviderUse(provider="fake", model="big", purpose="x", input_tokens=1_000_000)
    assert costs.call_cost(use, PRICES) == 0.0


def test_nothing_is_recorded_outside_a_collection() -> None:
    metering.record(ProviderUse(provider="p", model="m", purpose="x"))
    with metering.collecting() as uses:
        metering.record(ProviderUse(provider="p", model="m", purpose="x"))
    assert len(uses) == 1


def test_a_processed_source_has_its_calls_recorded_by_run(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    source_id = create_text(signed_in)
    run_pipeline(providers)
    with user_session(account[0]) as session:
        calls = list(session.scalars(select(ProviderCall)))
        runs = {run.id: run.kind for run in session.scalars(select(Run))}
    assert calls, "the fake model and embedder report their calls"
    # The questions about it are a job of their own, after it is in the atlas (D-148).
    assert all(str(call.source_id) == source_id for call in calls if call.purpose != "questions")
    seen = {(runs[call.run_id], call.purpose) for call in calls if call.run_id}
    assert any(kind == Stage.STATEMENTS.value for kind, _ in seen)
    assert any(purpose == "embed" for _, purpose in seen)


def test_the_source_shows_spend_by_stage_and_in_total(
    signed_in: TestClient, providers: Providers
) -> None:
    source_id = create_text(signed_in)
    run_pipeline(providers)
    source = signed_in.get(f"{API}/sources/{source_id}").json()
    by_stage = {stage["stage"]: stage["spend"] for stage in source["stages"]}
    assert by_stage["statements"]["calls"] >= 1
    assert by_stage["statements"]["input_tokens"] > 0
    assert by_stage["media"]["calls"] == 0
    total = source["total_spend"]
    assert total["calls"] == sum(spend["calls"] for spend in by_stage.values())
    # The fakes call nothing outside, so nothing was spent.
    assert total["unpriced_calls"] == 0
    assert total["cost_usd"] == 0
    listed = signed_in.get(f"{API}/sources").json()
    assert all(item["total_spend"] is None for item in listed)


def test_the_total_keeps_the_spend_of_earlier_runs(
    signed_in: TestClient, providers: Providers
) -> None:
    source_id = create_text(signed_in)
    run_pipeline(providers)
    first = signed_in.get(f"{API}/sources/{source_id}").json()["total_spend"]["calls"]
    response = signed_in.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "statements"})
    assert response.status_code == 200
    run_pipeline(providers)
    source = signed_in.get(f"{API}/sources/{source_id}").json()
    shown = sum(stage["spend"]["calls"] for stage in source["stages"])
    assert source["total_spend"]["calls"] > first
    assert source["total_spend"]["calls"] > shown, "retracted runs still count in the total"


def test_a_failed_stage_keeps_the_calls_it_made(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    source_id = create_text(signed_in)

    def refuse(request: ToolCall) -> dict[str, object]:
        metering.record(
            ProviderUse(provider="fake", model=request.model, purpose="paid", input_tokens=7)
        )
        raise StageError("model_refused")

    extraction = providers.extraction
    extraction.handlers = dict.fromkeys(extraction.handlers, refuse)  # type: ignore[attr-defined]
    run_pipeline(providers)
    with user_session(account[0]) as session:
        failed = session.scalars(select(Run).where(Run.status == "failed")).one()
        kept = list(session.scalars(select(ProviderCall).where(ProviderCall.run_id == failed.id)))
    assert [call.purpose for call in kept] == ["paid"]
    assert kept[0].input_tokens == 7
    source = signed_in.get(f"{API}/sources/{source_id}").json()
    assert source["status"] == "failed"
    assert source["total_spend"]["calls"] >= 1
