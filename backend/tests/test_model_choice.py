"""A model per use, chosen for a run and recorded on it (M6F-T12). Invented data only."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import ProviderCall, Run, Source
from atlas.db.session import user_session
from atlas.pipeline import models
from atlas.providers.base import Providers
from atlas.settings import get_settings
from tests.conftest import run_pipeline

API = "/api/v1"
TEXT = (
    "I felt anxious before the meeting on Monday.\n\n"
    "My manager Dana said the project was late, and I thought I had failed."
)


def create(client: TestClient, **more: object) -> dict[str, Any]:
    body = {
        "kind": "journal",
        "title": f"Entry {uuid.uuid4().hex[:6]}",
        "occurred_at": "2026-11-02T09:00:00Z",
        "text": TEXT + f" {uuid.uuid4().hex}",
        **more,
    }
    response = client.post(f"{API}/sources", json=body)
    assert response.status_code == 201, response.text
    return response.json()["source"]  # type: ignore[no-any-return]


def test_defaults_follow_the_two_shared_settings_until_a_slot_is_set() -> None:
    settings = get_settings()
    base = models.defaults(settings)
    assert (base.statements, base.concepts) == (settings.extraction_model,) * 2
    assert (base.speakers, base.match) == (settings.small_model,) * 2
    assert base.statements_effort == base.concepts_effort == settings.extraction_effort

    own = settings.model_copy(
        update={"concepts_model": "claude-opus-5-5", "concepts_effort": "high"}
    )
    changed = models.defaults(own)
    assert (changed.concepts, changed.concepts_effort) == ("claude-opus-5-5", "high")
    assert changed.statements == settings.extraction_model


def test_a_choice_is_taken_only_from_what_is_offered() -> None:
    settings = get_settings()
    assert models.validate_choice(settings, {"concepts": "claude-opus-5-5", "match": ""}) == {
        "concepts": "claude-opus-5-5"
    }
    for bad in ({"concepts": "some-other-model"}, {"concepts_effort": "extreme"}, {"judge": "x"}):
        with pytest.raises(models.InvalidChoice):
            models.validate_choice(settings, bad)
    # A stored choice that is no longer offered falls back to the default for its slot.
    stale = models.chosen(settings, {"concepts": "a-retired-model", "statements_effort": "low"})
    assert stale.concepts == settings.extraction_model and stale.statements_effort == "low"
    # Every offered model has a price, so its cost can be shown.
    assert set(settings.model_choices) <= set(settings.prices)


def test_the_choices_and_defaults_are_listed(signed_in: TestClient) -> None:
    listed = signed_in.get(f"{API}/model-choices").json()
    settings = get_settings()
    assert listed["models"] == settings.model_choices
    assert listed["defaults"]["concepts"] == settings.extraction_model
    assert "high" in listed["efforts"] and set(listed["prices"]) == set(settings.model_choices)
    assert listed["prices"]["claude-opus-5-5"] == {"input": 4.0, "output": 20.0}


def test_a_source_runs_with_its_own_models_and_each_run_records_them(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    choice = {
        "statements": "claude-haiku-5-5",
        "concepts": "claude-opus-5-5",
        "concepts_effort": "high",
    }
    source = create(signed_in, models=choice)
    assert source["models"]["concepts"] == "claude-opus-5-5"
    assert source["models"]["match"] == get_settings().small_model
    run_pipeline(providers)

    stages = {
        s["stage"]: s for s in signed_in.get(f"{API}/sources/{source['id']}").json()["stages"]
    }
    assert stages["statements"]["model"] == "claude-haiku-5-5"
    assert stages["statements"]["effort"] == get_settings().extraction_effort
    assert (stages["concepts"]["model"], stages["concepts"]["effort"]) == (
        "claude-opus-5-5",
        "high",
    )
    with user_session(account[0]) as session:
        by_purpose = {
            call.purpose: call.model
            for call in session.scalars(
                select(ProviderCall).where(ProviderCall.source_id == uuid.UUID(str(source["id"])))
            )
        }
    assert by_purpose["statements"] == "claude-haiku-5-5"
    assert by_purpose["concepts"] == "claude-opus-5-5"


def test_extract_again_can_change_the_models(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source = create(signed_in)
    run_pipeline(providers)
    again = signed_in.post(
        f"{API}/sources/{source['id']}/reprocess",
        json={"stage": "statements", "models": {"statements": "claude-fable-5-2"}},
    )
    assert again.status_code == 200 and again.json()["models"]["statements"] == "claude-fable-5-2"
    run_pipeline(providers)
    with user_session(account[0]) as session:
        runs = session.scalars(
            select(Run)
            .where(Run.source_id == uuid.UUID(str(source["id"])), Run.kind == "statements")
            .order_by(Run.started_at)
        ).all()
        assert [(r.status, r.model) for r in runs] == [
            ("retracted", get_settings().extraction_model),
            ("succeeded", "claude-fable-5-2"),
        ]
        stored = session.get(Source, uuid.UUID(str(source["id"])))
        assert stored is not None and stored.metadata_["models"] == {
            "statements": "claude-fable-5-2"
        }
    # Running again without a choice keeps the one the source has.
    kept = signed_in.post(f"{API}/sources/{source['id']}/reprocess", json={"stage": "concepts"})
    assert kept.json()["models"]["statements"] == "claude-fable-5-2"
    # An empty choice goes back to the defaults.
    cleared = signed_in.post(
        f"{API}/sources/{source['id']}/reprocess", json={"stage": "concepts", "models": {}}
    )
    assert cleared.json()["models"]["statements"] == get_settings().extraction_model


def test_a_model_that_is_not_offered_is_refused(signed_in: TestClient) -> None:
    response = signed_in.post(
        f"{API}/sources",
        json={
            "kind": "journal",
            "title": "Entry",
            "occurred_at": "2026-11-02T09:00:00Z",
            "text": TEXT,
            "models": {"concepts": "an-invented-model"},
        },
    )
    assert response.status_code == 422 and response.json()["error"]["code"] == "model_not_offered"
    assert signed_in.get(f"{API}/sources").json() == []
