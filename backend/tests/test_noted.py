""" "What Ljós noted" (M12-T4): the list, and confirm, correct and remove. Invented text."""

import json
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.live import all_rows
from atlas.db.models import CompanionNote, ItemEdit, Statement, StatementReview
from atlas.db.session import user_session
from atlas.providers.base import Providers
from atlas.providers.fakes import ScriptedConversationModel
from tests.conftest import run_pipeline
from tests.support import Builder, build_first_session

API = "/api/v1"
LINE = "I froze in the meeting. I felt dread before the review again."
SPAN = "I felt dread before the review again"
# The statement the fake extraction makes of "I felt dread before the review."
QUOTE = "I felt dread before the review"


def model_of(providers: Providers) -> ScriptedConversationModel:
    assert isinstance(providers.conversation, ScriptedConversationModel)
    return providers.conversation


def answer(text: str, **more: Any) -> dict[str, Any]:
    return {
        "text": text, "about_owner": False, "cited": [], "notes": [], "question": "none",
        "playback_answer": "none", "proposed_state": "same", "natural_break": False, **more,
    }  # fmt: skip


def note(play_back: bool = False) -> dict[str, Any]:
    return {
        "span": SPAN, "text": "Dread before a review.", "kind": "feeling", "play_back": play_back
    }  # fmt: skip


def say(client: TestClient, conversation_id: str, words: str) -> None:
    sent = client.post(f"{API}/conversations/{conversation_id}/turns", json={"text": words})
    assert sent.status_code == 200, sent.text
    json.loads(sent.text.splitlines()[-1])


def talked(client: TestClient, providers: Providers, script: list[Any], lines: list[str]) -> str:
    """A conversation with these owner lines, ended. Returns its id."""
    model_of(providers).script = list(script)
    conversation = str(client.post(f"{API}/conversations", json={}).json()["id"])
    for line in lines:
        say(client, conversation, line)
    client.post(f"{API}/conversations/{conversation}/end")
    return conversation


def noted(client: TestClient) -> dict[str, Any]:
    response = client.get(f"{API}/noted")
    assert response.status_code == 200, response.text
    found: dict[str, Any] = response.json()
    return found


def review(client: TestClient, statement_id: str, **body: Any) -> Any:
    return client.post(f"{API}/statements/{statement_id}/review", json=body)


def test_noted_needs_a_signed_in_user(client: TestClient) -> None:
    assert client.get(f"{API}/noted").status_code == 401
    assert review(client, str(uuid.uuid4()), verdict="confirmed").status_code == 401


def test_a_note_is_listed_before_its_words_are_in_the_atlas_and_as_a_statement_after(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    conversation = talked(
        signed_in, providers, [answer("That sounds hard.", notes=[note()])], [LINE]
    )
    # Nothing he keeps is hidden: the note shows before the worker has done anything.
    before = noted(signed_in)
    assert before["statements"] == []
    assert [(n["span"], n["text"], n["played_back"]) for n in before["notes"]] == [
        (SPAN, "Dread before a review.", False)
    ]
    assert before["notes"][0]["conversation_id"] == conversation

    run_pipeline(providers)
    after = noted(signed_in)
    assert after["notes"] == []
    quotes = [s["quote"] for s in after["statements"]]
    assert any("dread" in quote for quote in quotes)
    dread = next(s for s in after["statements"] if "dread" in s["quote"])
    assert dread["note"] == "Dread before a review." and dread["verdict"] is None
    assert dread["conversation_id"] == conversation
    assert "dread" in [c["name"] for c in dread["concepts"]]


def test_only_conversations_are_listed_and_newest_comes_first(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    with user_session(account[0]) as session:
        build_first_session(Builder(session, account[0]))
    assert noted(signed_in) == {"statements": [], "notes": []}
    talked(signed_in, providers, [], ["I felt dread before the review."])
    talked(signed_in, providers, [], ["I felt relieved after the review."])
    run_pipeline(providers)
    listed = noted(signed_in)["statements"]
    assert ["relieved" in s["quote"] for s in listed] == [True, False]


def test_a_verdict_from_playback_shows_and_the_owner_can_change_it(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    script = [
        answer("You felt dread. Do I have that right?", notes=[note(True)], question="follow"),
        answer("Good.", playback_answer="confirmed"),
    ]
    talked(signed_in, providers, script, [LINE, "Yes, that is right."])
    assert [(n["played_back"], n["verdict"]) for n in noted(signed_in)["notes"]] == [
        (True, "confirmed")
    ]
    run_pipeline(providers)
    dread = next(s for s in noted(signed_in)["statements"] if "dread" in s["quote"])
    assert (dread["verdict"], dread["verdict_origin"]) == ("confirmed", "playback")

    # The model read the "yes"; the owner has the last word on what they meant.
    changed = review(signed_in, dread["id"], verdict="wrong")
    assert changed.status_code == 200 and changed.json() == {"verdict": "wrong", "job": None}
    dread = next(s for s in noted(signed_in)["statements"] if s["id"] == dread["id"])
    assert (dread["verdict"], dread["verdict_origin"]) == ("wrong", "noted")
    with user_session(account[0]) as session:
        rows = session.scalars(select(StatementReview).order_by(StatementReview.created_at)).all()
        assert [(r.verdict, r.origin) for r in rows] == [
            ("confirmed", "playback"),
            ("wrong", "noted"),
        ]


def test_confirm_correct_and_remove(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    talked(signed_in, providers, [], ["I felt dread before the review."])
    run_pipeline(providers)
    statement = noted(signed_in)["statements"][0]
    assert statement["quote"] == QUOTE

    assert review(signed_in, statement["id"], verdict="confirmed").json()["job"] is None
    assert noted(signed_in)["statements"][0]["verdict"] == "confirmed"

    # A correction changes the restated text through the worker; the quote is verbatim.
    corrected = review(
        signed_in, statement["id"], verdict="wrong", text="I was uneasy before the review."
    )
    assert corrected.status_code == 200 and corrected.json()["job"]["status"] == "queued"
    with user_session(account[0]) as session:
        assert session.get(Statement, uuid.UUID(statement["id"])).text != (  # type: ignore[union-attr]
            "I was uneasy before the review."
        )
    run_pipeline(providers)
    after = noted(signed_in)["statements"][0]
    assert (after["text"], after["quote"], after["verdict"]) == (
        "I was uneasy before the review.",
        QUOTE,
        "wrong",
    )
    with user_session(account[0]) as session:
        edit = session.scalars(select(ItemEdit).where(ItemEdit.action == "edit")).one()
        assert (edit.after or {}).get("text") == "I was uneasy before the review."
        assert (edit.before or {}).get("text") == statement["text"]

    # Removing is a soft delete by the worker, logged, and the statement leaves the list.
    removed = review(signed_in, statement["id"], verdict="removed")
    assert removed.json()["job"]["status"] == "queued"
    run_pipeline(providers)
    assert noted(signed_in)["statements"] == []
    with user_session(account[0]) as session:
        row = session.scalars(
            all_rows(select(Statement).where(Statement.id == uuid.UUID(statement["id"])))
        ).one()
        assert row.deleted_at is not None
        assert session.scalars(select(ItemEdit).where(ItemEdit.action == "delete")).one()
        verdicts = session.scalars(
            select(StatementReview.verdict).order_by(StatementReview.created_at)
        ).all()
        assert verdicts == ["confirmed", "wrong", "removed"]
    deleted = signed_in.get(f"{API}/deleted").json()
    assert statement["id"] in [item["id"] for item in deleted]


def test_refusals(signed_in: TestClient, providers: Providers) -> None:
    assert review(signed_in, str(uuid.uuid4()), verdict="confirmed").status_code == 404
    talked(signed_in, providers, [], ["I felt dread before the review."])
    run_pipeline(providers)
    statement = noted(signed_in)["statements"][0]
    assert review(signed_in, statement["id"], verdict="perhaps").status_code == 422
    refused = review(signed_in, statement["id"], verdict="confirmed", text="Other words.")
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "text_without_correction"
    # The quote is the owner's exact words and no review can change it.
    assert noted(signed_in)["statements"][0]["quote"] == QUOTE


def test_a_note_can_be_dismissed_and_then_is_neither_listed_nor_linked(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    talked(signed_in, providers, [answer("That sounds hard.", notes=[note()])], [LINE])
    waiting = noted(signed_in)["notes"][0]
    assert signed_in.post(f"{API}/noted/notes/{waiting['id']}/dismiss").status_code == 204
    assert noted(signed_in)["notes"] == []
    assert signed_in.post(f"{API}/noted/notes/{uuid.uuid4()}/dismiss").status_code == 404
    run_pipeline(providers)
    with user_session(account[0]) as session:
        kept = session.scalars(select(CompanionNote)).one()
        assert (kept.state, kept.statement_id) == ("dismissed", None)
    # The owner's words still went through the pipeline; only his note is gone.
    dread = next(s for s in noted(signed_in)["statements"] if "dread" in s["quote"])
    assert dread["note"] is None


def test_another_owner_sees_and_changes_nothing(
    signed_in: TestClient, providers: Providers, other_user_id: uuid.UUID
) -> None:
    talked(signed_in, providers, [answer("That sounds hard.", notes=[note()])], [LINE])
    run_pipeline(providers)
    with user_session(other_user_id) as session:
        assert session.scalars(select(Statement)).all() == []
        assert session.scalars(select(StatementReview)).all() == []
        assert session.scalars(select(CompanionNote)).all() == []
