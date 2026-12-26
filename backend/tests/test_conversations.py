"""Talking with Ljós through the API, with the scripted model. Invented text only."""

import json
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from atlas.companion import conversations
from atlas.companion.context import RECENT_TURNS, build_context
from atlas.companion.prompts import load_prompt
from atlas.companion.reply import FALLBACK_TEXT
from atlas.db.models import CompanionState, Conversation, ConversationTurn, ProviderCall
from atlas.db.session import user_session
from atlas.providers.base import ConversationFailed, ConversationRequest, Providers
from atlas.providers.fakes import DEFAULT_REPLY, ScriptedConversationModel

API = "/api/v1"


def scripted(providers: Providers) -> ScriptedConversationModel:
    assert isinstance(providers.conversation, ScriptedConversationModel)
    return providers.conversation


def replies(providers: Providers) -> list[ConversationRequest]:
    """The requests for a reply; each is preceded by the turn's safety check."""
    return [r for r in scripted(providers).requests if r.purpose == "reply"]


def say(client: TestClient, conversation_id: str, words: str) -> list[dict[str, Any]]:
    response = client.post(f"{API}/conversations/{conversation_id}/turns", json={"text": words})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in response.text.splitlines()]


def test_conversations_need_a_signed_in_user(client: TestClient) -> None:
    assert client.get(f"{API}/conversations").status_code == 401
    assert client.post(f"{API}/conversations", json={}).status_code == 401


def test_a_conversation_runs_and_its_turns_are_stored(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    scripted(providers).script = ["That sounds like a long week."]
    started = signed_in.post(f"{API}/conversations", json={"opened_from": "home"})
    assert started.status_code == 201
    conversation = started.json()
    assert conversation["state"] == "listening" and conversation["turns"] == []

    events = say(signed_in, conversation["id"], "  The week was long.  ")
    assert [event["type"] for event in events] == [
        "owner_turn", "delta", "delta", "delta", "delta", "delta", "delta", "ljos_turn"
    ]  # fmt: skip
    assert events[0]["turn"]["text"] == "The week was long." and events[0]["turn"]["idx"] == 0
    assert "".join(e["text"] for e in events if e["type"] == "delta") == events[-1]["turn"]["text"]
    assert events[-1]["turn"] == events[-1]["turn"] | {"role": "ljos", "idx": 1}

    # The model was given the owner's words as the last message, and the standing block.
    request = replies(providers)[0]
    assert [(m.role, m.text) for m in request.messages] == [("owner", "The week was long.")]
    assert request.system[0].text == load_prompt("persona", 1) and request.system[0].cache
    assert "listening" in request.system[1].text

    say(signed_in, conversation["id"], "And a second thing.")
    read = signed_in.get(f"{API}/conversations/{conversation['id']}").json()
    assert [(t["role"], t["text"]) for t in read["turns"]] == [
        ("owner", "The week was long."),
        ("ljos", "That sounds like a long week."),
        ("owner", "And a second thing."),
        ("ljos", DEFAULT_REPLY),
    ]
    # The second request carried the earlier turns in order.
    assert [m.role for m in replies(providers)[1].messages] == ["owner", "ljos", "owner"]
    listed = signed_in.get(f"{API}/conversations").json()
    assert [(c["id"], c["turn_count"]) for c in listed] == [(conversation["id"], 4)]

    with user_session(account[0]) as session:
        turns = session.scalars(select(ConversationTurn).order_by(ConversationTurn.idx)).all()
        assert [t.input_mode for t in turns] == ["typed", None, "typed", None]
        # Ljós's turns never point at a segment; his carry the model and prompt version.
        assert all(t.segment_id is None for t in turns)
        assert turns[1].prompt_version == "persona_v1+grounding_v4+answering_v1" and turns[1].model
        assert turns[0].model is None and turns[0].prompt_version is None
        state = session.scalars(select(CompanionState)).one()
        assert str(state.last_conversation_id) == conversation["id"] and state.last_seen_at
        # Each reply's call is kept, with counts only.
        calls = session.scalars(select(ProviderCall)).all()
        # The check, the embedding of the message for retrieval, then the reply.
        # Rows come back in no promised order, so they are counted, not sequenced.
        assert sorted(c.purpose for c in calls) == sorted(["safety_check", "embed", "reply"] * 2)
    # The order is read from the model itself: the check comes before each reply.
    asked = [request.purpose for request in scripted(providers).requests]
    assert asked == ["safety_check", "reply", "safety_check", "reply"]


def test_starting_again_returns_the_open_conversation_until_it_ends(
    signed_in: TestClient,
) -> None:
    first = signed_in.post(f"{API}/conversations", json={}).json()
    say(signed_in, first["id"], "An invented line.")
    again = signed_in.post(f"{API}/conversations", json={"state": "quiet"})
    assert again.status_code == 200
    assert again.json()["id"] == first["id"] and len(again.json()["turns"]) == 2
    # The owner picked his state by hand.
    assert again.json()["state"] == "quiet"

    ended = signed_in.post(f"{API}/conversations/{first['id']}/end")
    assert ended.status_code == 200 and ended.json()["ended_at"] is not None
    refused = signed_in.post(f"{API}/conversations/{first['id']}/turns", json={"text": "More."})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "conversation_ended"

    fresh = signed_in.post(f"{API}/conversations", json={})
    assert fresh.status_code == 201 and fresh.json()["id"] != first["id"]


def test_an_open_conversation_from_an_earlier_sitting_is_ended_at_the_next_start(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    old = signed_in.post(f"{API}/conversations", json={}).json()
    say(signed_in, old["id"], "An invented line.")
    with user_session(account[0]) as session:
        session.execute(
            text("UPDATE conversation_turns SET created_at = now() - interval '7 hours'")
        )
        session.execute(text("UPDATE conversations SET started_at = now() - interval '8 hours'"))
    fresh = signed_in.post(f"{API}/conversations", json={})
    assert fresh.status_code == 201 and fresh.json()["id"] != old["id"]
    assert signed_in.get(f"{API}/conversations/{old['id']}").json()["ended_at"] is not None


@pytest.mark.parametrize(
    ("words", "code"),
    [("   ", "empty_turn"), ("x" * (conversations.MAX_TURN_CHARS + 1), "turn_too_long")],
)
def test_an_empty_or_overlong_turn_is_refused_and_not_stored(
    signed_in: TestClient, providers: Providers, words: str, code: str
) -> None:
    conversation = signed_in.post(f"{API}/conversations", json={}).json()
    response = signed_in.post(
        f"{API}/conversations/{conversation['id']}/turns", json={"text": words}
    )
    assert response.status_code == 422 and response.json()["error"]["code"] == code
    assert words.strip()[:20] not in response.text or not words.strip()
    assert signed_in.get(f"{API}/conversations/{conversation['id']}").json()["turns"] == []
    assert scripted(providers).requests == []


def test_an_unknown_conversation_is_not_found(signed_in: TestClient) -> None:
    missing = uuid.uuid4()
    assert signed_in.get(f"{API}/conversations/{missing}").status_code == 404
    assert signed_in.post(f"{API}/conversations/{missing}/end").status_code == 404
    turn = signed_in.post(f"{API}/conversations/{missing}/turns", json={"text": "Hello."})
    assert turn.status_code == 404


def test_when_the_model_fails_the_owner_turn_is_kept_and_a_fixed_line_is_said(
    signed_in: TestClient, providers: Providers
) -> None:
    # A reply is checked whole before any of it is shown (M11), so a failure never
    # leaves half a reply on the screen.
    scripted(providers).script = [ConversationFailed("model_unavailable")]
    conversation = signed_in.post(f"{API}/conversations", json={}).json()
    events = say(signed_in, conversation["id"], "An invented line.")
    kinds = [event["type"] for event in events]
    assert kinds[0] == "owner_turn" and kinds[-2:] == ["failed", "ljos_turn"]
    assert kinds.count("delta") == 0
    assert events[-2]["code"] == "model_unavailable"
    assert events[-1]["turn"]["text"] == FALLBACK_TEXT
    turns = signed_in.get(f"{API}/conversations/{conversation['id']}").json()["turns"]
    assert [t["text"] for t in turns] == ["An invented line.", FALLBACK_TEXT]


def test_one_user_cannot_see_or_speak_in_anothers_conversation(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    with user_session(other_user_id) as session:
        theirs = Conversation(user_id=other_user_id)
        session.add(theirs)
        session.flush()
        theirs_id = theirs.id
    assert signed_in.get(f"{API}/conversations").json() == []
    assert signed_in.get(f"{API}/conversations/{theirs_id}").status_code == 404
    spoken = signed_in.post(f"{API}/conversations/{theirs_id}/turns", json={"text": "Hello."})
    assert spoken.status_code == 404


def test_the_context_keeps_the_latest_turns_and_starts_with_the_owner() -> None:
    turns = [
        ConversationTurn(idx=i, role="owner" if i % 2 == 0 else "ljos", text=f"line {i}")
        for i in range(RECENT_TURNS + 5)
    ]
    context = build_context("quiet", turns)
    assert context.messages[0].role == "owner" and context.messages[-1].text == turns[-1].text
    assert RECENT_TURNS - 1 <= len(context.messages) <= RECENT_TURNS
    assert "quiet" in context.system[1].text and context.prompt_version == "persona_v1+grounding_v4"


def test_the_standing_prompt_leaves_its_note_for_people_out() -> None:
    sent = load_prompt("persona", 1)
    assert "<!--" not in sent and "placeholder" not in sent.casefold()
    assert sent.startswith("You are Ljós")
