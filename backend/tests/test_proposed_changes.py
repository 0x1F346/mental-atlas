"""Changes the pipeline proposes to what is already in the atlas (D-147). Invented text only."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import Edge, ItemEdit, Node, Run
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import SourceKind
from atlas.pipeline.stages import StageError
from atlas.providers.base import Providers, ToolCall
from atlas.review.edits import PROPOSED
from atlas.review.modes import ReviewMode, set_review_modes
from tests.conftest import run_pipeline
from tests.test_item_edits import API, done, landmark, names
from tests.test_review_api import decide

FIRST = "I felt dread before the review and went quiet. I was so ashamed of it."
LATER = "The dread is gone, I worked through it. I went quiet once more, and I am not ashamed."

type Account = tuple[uuid.UUID, str]


def add(client: TestClient, providers: Providers, text: str, day: int) -> str:
    sent = client.post(
        f"{API}/sources",
        json={
            "kind": "journal",
            "title": f"Invented day {day}",
            "occurred_at": f"2026-03-{day:02}T18:00:00Z",
            "text": text,
        },
    )
    assert sent.status_code == 201, sent.text
    run_pipeline(providers)
    return str(sent.json()["source"]["id"])


def review_on(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        set_review_modes(session, user_id, {SourceKind.JOURNAL: ReviewMode.ALWAYS})


def propose(providers: Providers, *changes: dict[str, Any]) -> list[ToolCall]:
    """Has the fake model propose these; `target`, and a merge's `to`, name a concept or a
    relationship type. Returns the calls it was asked, as they come."""
    asked: list[ToolCall] = []

    def answer(request: ToolCall) -> dict[str, Any]:
        asked.append(request)
        handles = {**request.context["concepts"], **request.context["relationships"]}
        return {
            "changes": [
                {
                    "statements": ["T1"],
                    "why": "You said it is behind you.",
                    **change,
                    "target": handles.get(change["target"], change["target"]),
                    "to": handles[change["to"]]
                    if change["action"] == "merge"
                    else change.get("to", ""),
                }
                for change in changes
            ]
        }

    providers.extraction.handlers["changes"] = answer  # type: ignore[attr-defined]
    return asked


def window(client: TestClient, source_id: str) -> dict[str, Any]:
    doc: dict[str, Any] = client.get(f"{API}/sources/{source_id}/review").json()
    return doc


def commit(client: TestClient, providers: Providers, source_id: str, changes: str) -> None:
    """Approves every new item, gives every change this verdict, and commits."""
    for change in window(client, source_id)["changes"]:
        assert decide(client, source_id, change["key"], verdict=changes).status_code == 200
    client.post(f"{API}/sources/{source_id}/review/bulk", json={})
    sent = client.post(f"{API}/sources/{source_id}/review/commit")
    assert sent.status_code == 200, sent.text
    run_pipeline(providers)
    assert client.get(f"{API}/sources/{source_id}").json()["status"] == "ready"


@pytest.fixture
def begun(signed_in: TestClient, providers: Providers, account: Account) -> TestClient:
    """An atlas with one source in it, and review switched on for the next."""
    add(signed_in, providers, FIRST, 2)
    review_on(account[0])
    return signed_in


def test_an_approved_change_is_made_as_the_owners_edit_and_only_then(
    begun: TestClient, providers: Providers, account: Account
) -> None:
    dread = landmark(begun, "dread")
    propose(providers, {"action": "mark", "target": "dread", "to": "resolved"})
    source_id = add(begun, providers, LATER, 9)

    [change] = window(begun, source_id)["changes"]
    assert change["action"] == "mark"
    assert change["concept"]["name"] == "dread"
    assert (change["before"], change["after"]) == (None, "resolved")
    assert change["quotes"][0]["quote"] in LATER
    # Nothing is changed while it waits.
    assert landmark(begun, "dread")["over"] is None

    commit(begun, providers, source_id, "approved")
    assert landmark(begun, "dread")["over"] == "resolved"
    [entry] = begun.get(f"{API}/nodes/{dread['id']}/history").json()
    assert entry["action"] == "edit" and entry["proposed"]
    # The mark is shown in words, and is not among the values.
    assert PROPOSED not in entry["after"]
    with user_session(account[0]) as session:
        [row] = session.scalars(select(ItemEdit)).all()
        assert uuid.UUID((row.after or {})[PROPOSED])


def test_a_rejected_change_does_nothing(begun: TestClient, providers: Providers) -> None:
    propose(providers, {"action": "delete", "target": "dread"})
    source_id = add(begun, providers, LATER, 9)
    commit(begun, providers, source_id, "rejected")
    assert "dread" in names(begun)
    assert begun.get(f"{API}/nodes/{landmark(begun, 'dread')['id']}/history").json() == []


def test_each_kind_of_change_does_what_it_says(
    begun: TestClient, providers: Providers, account: Account
) -> None:
    propose(
        providers,
        {"action": "rename", "target": "dread", "to": "the old dread"},
        {"action": "describe", "target": "dread", "to": "It came before every review."},
        {"action": "move", "target": "dread", "to": "love"},
        {"action": "merge", "target": "shame", "to": "dread"},
        {"action": "retype", "target": "going quiet", "to": "event"},
    )
    source_id = add(begun, providers, LATER, 9)
    shown = {c["action"]: c for c in window(begun, source_id)["changes"]}
    assert set(shown) == {"rename", "describe", "move", "merge", "retype"}
    assert (shown["rename"]["before"], shown["rename"]["after"]) == ("dread", "the old dread")
    assert shown["merge"]["after"] == "dread"
    commit(begun, providers, source_id, "approved")

    dread = landmark(begun, "the old dread")
    detail = begun.get(f"{API}/nodes/{dread['id']}").json()
    assert detail["description"] == "It came before every review."
    assert detail["life_area"] == "love"
    assert "shame" in detail["aliases"] and "shame" not in names(begun)
    assert landmark(begun, "going quiet")["type"] == "event"
    # What it is found by was made again from its new words.
    with user_session(account[0]) as session:
        node = session.get_one(Node, uuid.UUID(dread["id"]))
        assert node.embedding is not None


def test_a_connection_can_be_ended_on_the_day_it_was_said(
    begun: TestClient, providers: Providers, account: Account
) -> None:
    with user_session(account[0]) as session:
        edge = session.scalars(select(Edge).where(Edge.type == "LED_TO")).first()
        assert edge is not None
        edge_id = edge.id
    propose(providers, {"action": "end", "target": "LED_TO"})
    source_id = add(begun, providers, LATER, 9)
    [change] = window(begun, source_id)["changes"]
    assert change["concept"] is None and change["relationship"]["type"] == "LED_TO"
    assert change["after"] == "2026-03-09"
    commit(begun, providers, source_id, "approved")
    with user_session(account[0]) as session:
        ended = session.get_one(Edge, edge_id)
        assert ended.valid_to is not None and ended.valid_to.isoformat() == "2026-03-09"


@pytest.mark.parametrize(
    "change",
    [
        {"action": "mark", "target": "dread", "to": "vanished"},
        {"action": "mark", "target": "nothing like it", "to": "past"},
        {"action": "mark", "target": "dread", "to": "resolved", "statements": ["T99"]},
        {"action": "merge", "target": "dread", "to": "going quiet"},  # Two different types.
        {"action": "merge", "target": "dread", "to": "dread"},
        {"action": "rename", "target": "dread", "to": "dread"},  # Nothing would change.
        {"action": "rename", "target": "dread", "to": ""},
        {"action": "retype", "target": "dread", "to": "pattern"},
        # It would take its connections with it, which only the owner can agree to.
        {"action": "retype", "target": "going quiet", "to": "situation"},
        {"action": "end", "target": "dread"},
        {"action": "invent", "target": "dread", "to": "x"},
    ],
)
def test_a_change_that_could_not_be_made_never_reaches_the_owner(
    begun: TestClient, providers: Providers, change: dict[str, Any]
) -> None:
    propose(providers, change)
    source_id = add(begun, providers, LATER, 9)
    assert window(begun, source_id)["changes"] == []
    assert landmark(begun, "dread")["over"] is None


def test_the_owners_own_concept_is_not_shown_to_the_model(
    begun: TestClient, providers: Providers
) -> None:
    asked = propose(providers)
    add(begun, providers, LATER, 9)
    assert len(asked) == 1
    assert "dread" in asked[0].context["concepts"]
    assert "Me" not in asked[0].context["concepts"]


def test_nothing_is_proposed_when_review_is_off(
    signed_in: TestClient, providers: Providers
) -> None:
    add(signed_in, providers, FIRST, 2)
    asked = propose(providers, {"action": "delete", "target": "dread"})
    add(signed_in, providers, LATER, 9)
    assert asked == [] and "dread" in names(signed_in)


def test_a_change_goes_when_the_words_it_rests_on_are_rejected(
    begun: TestClient, providers: Providers
) -> None:
    propose(providers, {"action": "mark", "target": "dread", "to": "resolved"})
    source_id = add(begun, providers, LATER, 9)
    [change] = window(begun, source_id)["changes"]
    decide(begun, source_id, change["quotes"][0]["statement_key"], verdict="rejected")
    commit(begun, providers, source_id, "approved")
    assert landmark(begun, "dread")["over"] is None


def test_a_change_to_what_is_gone_meanwhile_does_not_hold_up_the_rest(
    begun: TestClient, providers: Providers
) -> None:
    shame = landmark(begun, "shame")
    propose(
        providers,
        {"action": "rename", "target": "shame", "to": "old shame"},
        {"action": "mark", "target": "dread", "to": "resolved"},
    )
    source_id = add(begun, providers, "The dread is gone, I worked through it.", 9)
    assert len(window(begun, source_id)["changes"]) == 2
    done(begun, providers, begun.delete(f"{API}/nodes/{shame['id']}"))
    commit(begun, providers, source_id, "approved")
    assert landmark(begun, "dread")["over"] == "resolved"
    assert "old shame" not in names(begun)


def test_the_button_for_the_rest_leaves_changes_alone_and_a_commit_waits_for_them(
    begun: TestClient, providers: Providers
) -> None:
    propose(providers, {"action": "delete", "target": "dread"})
    source_id = add(begun, providers, LATER, 9)
    doc = begun.post(f"{API}/sources/{source_id}/review/bulk", json={}).json()
    assert doc["changes"][0]["decision"] is None and not doc["can_commit"]
    refused = begun.post(f"{API}/sources/{source_id}/review/commit")
    assert refused.json()["error"]["code"] == "review_incomplete"
    edited = decide(
        begun, source_id, doc["changes"][0]["key"], verdict="edited", edited={"to": "x"}
    )
    assert edited.status_code == 422
    doc = begun.post(f"{API}/sources/{source_id}/review/bulk", json={"group": "changes"}).json()
    assert doc["can_commit"]


def test_a_decision_on_a_change_is_kept_when_the_source_is_read_again(
    begun: TestClient, providers: Providers
) -> None:
    propose(providers, {"action": "mark", "target": "dread", "to": "resolved"})
    source_id = add(begun, providers, LATER, 9)
    [change] = window(begun, source_id)["changes"]
    decide(begun, source_id, change["key"], verdict="rejected", reason="over_reach")
    begun.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "concepts"})
    run_pipeline(providers)
    [again] = window(begun, source_id)["changes"]
    assert again["decision"]["verdict"] == "rejected" and again["decision"]["carried"]


def test_a_change_already_made_is_not_made_twice(
    begun: TestClient, providers: Providers, account: Account
) -> None:
    propose(providers, {"action": "mark", "target": "dread", "to": "resolved"})
    source_id = add(begun, providers, LATER, 9)
    commit(begun, providers, source_id, "approved")
    begun.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "concepts"})
    run_pipeline(providers)
    # It is so already, so it is not proposed again.
    assert window(begun, source_id)["changes"] == []
    commit(begun, providers, source_id, "approved")
    with user_session(account[0]) as session:
        assert len(session.scalars(select(ItemEdit)).all()) == 1


def test_an_old_yes_does_not_undo_what_the_owner_chose_since(
    begun: TestClient, providers: Providers
) -> None:
    dread = landmark(begun, "dread")
    propose(providers, {"action": "mark", "target": "dread", "to": "resolved"})
    source_id = add(begun, providers, LATER, 9)
    commit(begun, providers, source_id, "approved")
    back = begun.patch(
        f"{API}/nodes/{dread['id']}",
        json={"changes": {"attributes": {"time_status": "current"}}},
    )
    done(begun, providers, back)
    begun.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "concepts"})
    run_pipeline(providers)
    # It may be suggested again, and then it is asked again.
    [again] = window(begun, source_id)["changes"]
    assert again["decision"] is None


def test_two_merges_in_a_row_are_both_made(
    begun: TestClient, providers: Providers, account: Account
) -> None:
    with user_session(account[0]) as session:
        quiet = session.scalars(select(Node).where(Node.name == "going quiet")).one()
        quiet.type = "feeling"  # Only what is of one type can be merged.
    propose(
        providers,
        {"action": "merge", "target": "shame", "to": "going quiet"},
        {"action": "merge", "target": "dread", "to": "shame"},
    )
    source_id = add(begun, providers, LATER, 9)
    assert len(window(begun, source_id)["changes"]) == 2
    commit(begun, providers, source_id, "approved")
    assert {"dread", "shame"}.isdisjoint(names(begun))


def test_the_run_says_that_it_was_asked_and_what_was_left_out(
    begun: TestClient, providers: Providers, account: Account
) -> None:
    propose(
        providers,
        {"action": "mark", "target": "dread", "to": "resolved"},
        {"action": "mark", "target": "dread", "to": "vanished"},
    )
    source_id = add(begun, providers, LATER, 9)
    with user_session(account[0]) as session:
        run = session.scalars(
            select(Run).where(Run.source_id == source_id, Run.kind == "concepts")
        ).one()
        assert run.prompt_version is not None and run.prompt_version.endswith("+changes_v1")
        counts = (run.raw_output or {})["counts"]
        assert (counts["changes"], counts["changes_dropped"]) == (1, 1)


def test_a_model_that_declines_costs_the_source_nothing_else(
    begun: TestClient, providers: Providers
) -> None:
    def decline(_: ToolCall) -> dict[str, Any]:
        raise StageError("model_refused")

    providers.extraction.handlers["changes"] = decline  # type: ignore[attr-defined]
    source_id = add(begun, providers, LATER, 9)
    doc = window(begun, source_id)
    assert doc["statements"] and doc["changes"] == []


def test_a_diagnosis_is_never_changed_by_a_proposal(
    begun: TestClient, providers: Providers, account: Account
) -> None:
    with user_session(account[0]) as session:
        dread = session.scalars(select(Node).where(Node.name == "dread")).one()
        dread.type, dread.kind = "trait", "diagnosis"
    propose(providers, {"action": "mark", "target": "dread", "to": "resolved"})
    source_id = add(begun, providers, LATER, 9)
    assert window(begun, source_id)["changes"] == []
    # Nor is what it is connected to.
    propose(providers, {"action": "end", "target": "LED_TO"})
    source_id = add(begun, providers, LATER + " It was hard.", 12)
    assert window(begun, source_id)["changes"] == []


def test_the_quality_page_counts_each_kind_of_change_once(
    begun: TestClient, providers: Providers
) -> None:
    propose(
        providers,
        {"action": "mark", "target": "dread", "to": "resolved"},
        {"action": "delete", "target": "shame"},
    )
    source_id = add(begun, providers, LATER, 9)
    for change in window(begun, source_id)["changes"]:
        verdict = "approved" if change["action"] == "mark" else "rejected"
        decide(begun, source_id, change["key"], verdict=verdict)
    begun.post(f"{API}/sources/{source_id}/review/bulk", json={})
    begun.post(f"{API}/sources/{source_id}/review/commit")
    run_pipeline(providers)
    report = begun.get(f"{API}/review/quality").json()
    by_change = {row["key"]: (row["approved"], row["rejected"]) for row in report["by_change"]}
    assert by_change == {"mark": (1, 0), "delete": (0, 1)}
    # The edit it became is the same choice, not a correction made afterwards.
    assert report["total"]["changed_after"] == 0


def test_what_was_deleted_meanwhile_is_not_named_in_review(
    begun: TestClient, providers: Providers
) -> None:
    dread = landmark(begun, "dread")
    propose(
        providers,
        {"action": "mark", "target": "dread", "to": "resolved"},
        {"action": "merge", "target": "shame", "to": "dread"},
    )
    source_id = add(begun, providers, LATER, 9)
    done(begun, providers, begun.delete(f"{API}/nodes/{dread['id']}"))
    shown = {c["action"]: c for c in window(begun, source_id)["changes"]}
    assert shown["mark"]["concept"] is None
    assert shown.get("merge", {}).get("after") != "dread"
