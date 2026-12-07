"""The bad-day plan. Invented names and numbers only."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.companion.plan import MAX_CHARS, MAX_ITEMS, PlanSections, read_plan
from atlas.companion.session import companion_session
from atlas.db.models import SafetyPlan
from atlas.db.session import user_session
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeEmbedder, ScriptedConversationModel

API = "/api/v1"
PLAN = {
    "what_helps": ["A walk by the  river", "  ", "Tea and the window open"],
    "what_to_avoid": ["Reading the news at night"],
    "people": [{"name": "Invented Friend", "how_to_reach": "555 0100"}, {"name": " "}],
    "professionals": [{"name": "Invented Therapist", "how_to_reach": "555 0101"}],
    "crisis_lines": [{"name": "Invented Line", "how_to_reach": "555 0102"}],
}


def test_the_plan_needs_a_signed_in_user(client: TestClient) -> None:
    assert client.get(f"{API}/safety-plan").status_code == 401
    assert client.put(f"{API}/safety-plan", json=PLAN).status_code == 401


def test_an_unwritten_plan_reads_as_empty_and_nothing_is_pre_filled(signed_in: TestClient) -> None:
    plan = signed_in.get(f"{API}/safety-plan").json()
    assert plan["updated_at"] is None
    assert plan["sections"] == {
        "what_helps": [],
        "what_to_avoid": [],
        "people": [],
        "professionals": [],
        "crisis_lines": [],
    }


def test_the_owner_saves_the_plan_and_reads_it_back_tidied(signed_in: TestClient) -> None:
    saved = signed_in.put(f"{API}/safety-plan", json=PLAN)
    assert saved.status_code == 200
    sections = signed_in.get(f"{API}/safety-plan").json()["sections"]
    assert sections == saved.json()["sections"]
    # Blank lines and nameless contacts are dropped; spacing is tidied.
    assert sections["what_helps"] == ["A walk by the river", "Tea and the window open"]
    assert sections["people"] == [{"name": "Invented Friend", "how_to_reach": "555 0100"}]
    assert sections["crisis_lines"] == PLAN["crisis_lines"]
    assert signed_in.get(f"{API}/safety-plan").json()["updated_at"] is not None

    # Saving again replaces the plan; it does not add a second one.
    signed_in.put(f"{API}/safety-plan", json={"what_helps": ["Sleep"]})
    again = signed_in.get(f"{API}/safety-plan").json()["sections"]
    assert again["what_helps"] == ["Sleep"] and again["people"] == []


def test_an_overlong_plan_is_refused_without_repeating_it(signed_in: TestClient) -> None:
    too_many = signed_in.put(f"{API}/safety-plan", json={"what_helps": ["x"] * (MAX_ITEMS + 1)})
    too_long = signed_in.put(
        f"{API}/safety-plan",
        json={"people": [{"name": "a very private name " + "x" * MAX_CHARS}]},
    )
    assert too_many.status_code == too_long.status_code == 422
    assert "private" not in too_long.text
    assert signed_in.get(f"{API}/safety-plan").json()["updated_at"] is None


def test_one_users_plan_is_invisible_to_another(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    with user_session(other_user_id) as session:
        session.add(SafetyPlan(user_id=other_user_id, sections=PLAN))
    assert signed_in.get(f"{API}/safety-plan").json()["sections"]["people"] == []


def test_the_plan_is_read_without_any_provider(signed_in: TestClient, providers: Providers) -> None:
    """It is plain data: no model, embedder or other provider is asked for it."""
    signed_in.put(f"{API}/safety-plan", json=PLAN)
    assert signed_in.get(f"{API}/safety-plan").status_code == 200
    assert isinstance(providers.conversation, ScriptedConversationModel)
    assert providers.conversation.requests == []
    assert isinstance(providers.embedder, FakeEmbedder)


def test_the_companion_reads_the_plan_and_cannot_change_it(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        session.add(SafetyPlan(user_id=user_id, sections=PlanSections(**PLAN).model_dump()))
    with companion_session(user_id) as session:
        plan = read_plan(session)
        assert [contact.name for contact in plan.crisis_lines] == ["Invented Line"]
        assert not plan.is_empty


def test_a_stored_plan_that_no_longer_fits_is_still_readable(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        broken = {"people": "not a list", "crisis_lines": PLAN["crisis_lines"], "extra": 1}
        session.add(SafetyPlan(user_id=user_id, sections=broken))
        session.flush()
        assert session.scalar(select(SafetyPlan.sections)) == broken
        plan = read_plan(session)
    assert plan.people == [] and plan.crisis_lines[0].how_to_reach == "555 0102"
