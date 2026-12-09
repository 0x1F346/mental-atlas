"""The safety check and the turns it must not miss (review 2026-12, rule 16).

Invented text only.
"""

import threading
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.companion import conversations, reply
from atlas.companion.session import companion_session
from atlas.db.models import ConversationTurn, SafetyEvent
from atlas.db.session import user_session
from atlas.providers.base import ConversationRequest, Providers
from atlas.providers.fakes import fake_safety_check
from tests.test_safety import CRISIS_LINE, purposes, say, scripted, start

ORDINARY = "An invented ordinary line."


def stored_turns(user_id: uuid.UUID) -> list[ConversationTurn]:
    with user_session(user_id) as session:
        return list(session.scalars(select(ConversationTurn).order_by(ConversationTurn.idx)).all())


def test_a_message_sent_while_he_is_still_answering_is_checked_before_any_model_reads_it(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    """Two owner turns close together: the first reply's thread must not answer the
    second turn under the first turn's verdict."""
    model = scripted(providers)
    entered, release = threading.Event(), threading.Event()

    def slow_check(request: ConversationRequest) -> dict[str, Any]:
        # Only the first reply's own check is slow.
        if not entered.is_set():
            entered.set()
            assert release.wait(20)
        return fake_safety_check(request)

    model.handlers["safety_check"] = slow_check
    conversation = start(signed_in)
    first: list[list[dict[str, Any]]] = []
    sender = threading.Thread(target=lambda: first.append(say(signed_in, conversation, ORDINARY)))
    sender.start()
    assert entered.wait(20)
    # The second message arrives while the first is still being checked.
    second = say(signed_in, conversation, CRISIS_LINE)
    assert second[-1]["turn"]["script"] == "crisis"
    release.set()
    sender.join(30)
    assert first

    # No model was asked for a reply at any point: the crisis turn was the latest.
    assert "reply" not in purposes(model)
    turns = stored_turns(account[0])
    assert [turn.model for turn in turns if turn.role == conversations.LJOS] == [None]
    assert [turn.safety_class for turn in turns if turn.role == conversations.OWNER] == [
        "none", "crisis"
    ]  # fmt: skip
    # The first request is told its reply gave way; it does not end in silence.
    assert [event["type"] for event in first[0]] == ["owner_turn", "failed"]
    assert first[0][-1]["code"] == "superseded"


def test_a_turn_that_was_never_checked_is_checked_before_the_next_reply(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    """An owner turn left without a verdict (its reply never got written) is not handed
    to the reply model unread by the check."""
    conversation = start(signed_in)
    with companion_session(account[0]) as session:
        conversations.add_owner_turn(session, uuid.UUID(conversation), CRISIS_LINE)

    events = say(signed_in, conversation, ORDINARY)
    # The crisis script was never said for it, so it is said now.
    assert events[-1]["turn"]["script"] == "crisis"
    assert "reply" not in purposes(scripted(providers))
    turns = stored_turns(account[0])
    assert [turn.safety_class for turn in turns if turn.role == conversations.OWNER] == [
        "crisis", "none"
    ]  # fmt: skip
    with user_session(account[0]) as session:
        assert [event.class_ for event in session.scalars(select(SafetyEvent))] == ["crisis"]


def test_a_crisis_turn_gets_its_script_even_if_the_cost_of_the_check_cannot_be_stored(
    signed_in: TestClient,
    account: tuple[uuid.UUID, str],
    providers: Providers,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("an invented failure")

    monkeypatch.setattr(reply, "ProviderCall", broken)
    scripted(providers).handlers["safety_check"] = lambda request: {"class": "crisis"}
    events = say(signed_in, start(signed_in), "An invented indirect line.")
    assert events[-1]["type"] == "ljos_turn" and events[-1]["turn"]["script"] == "crisis"
    turns = stored_turns(account[0])
    assert [turn.safety_class for turn in turns] == ["crisis", None]
