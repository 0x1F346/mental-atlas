"""A retracted conversation stays retracted (review 2026-12). Invented text only."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from atlas.companion import greeting
from atlas.companion.session import companion_session
from atlas.db.models import Conversation, Segment, Source, Statement
from atlas.db.session import user_session
from atlas.providers.base import Providers
from atlas.providers.fakes import ScriptedConversationModel
from tests.conftest import run_pipeline
from tests.test_chat_batches import API, ljos_says, say, start


def chat_rows(user_id: uuid.UUID) -> tuple[int, int, int]:
    with user_session(user_id) as session:
        return (
            session.scalar(select(func.count()).select_from(Source)) or 0,
            session.scalar(select(func.count()).select_from(Segment)) or 0,
            session.scalar(select(func.count()).select_from(Statement)) or 0,
        )


def test_a_deleted_conversation_source_is_not_made_again_when_the_conversation_ends_twice(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    ljos_says(providers)
    conversation = start(signed_in)
    say(signed_in, conversation, "I felt dread before the review. Dana is my manager.")
    ended = signed_in.post(f"{API}/conversations/{conversation}/end").json()
    run_pipeline(providers)
    sources, segments, statements = chat_rows(account[0])
    assert (sources, segments) == (1, 1) and statements > 0

    assert signed_in.delete(f"{API}/sources/{ended['source_id']}").status_code == 204
    run_pipeline(providers)
    assert chat_rows(account[0]) == (0, 0, 0)

    # Ending it once more (a second tab, a repeated request) brings nothing back.
    again = signed_in.post(f"{API}/conversations/{conversation}/end")
    assert again.status_code == 200
    run_pipeline(providers)
    assert chat_rows(account[0]) == (0, 0, 0)


def test_a_conversation_whose_source_was_deleted_takes_no_more_turns_and_is_not_remembered(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    ljos_says(providers)
    conversation = start(signed_in)
    say(signed_in, conversation, "I felt dread before the review. Dana is my manager.")
    run_pipeline(providers)
    with user_session(account[0]) as session:
        source_id = session.scalars(select(Source.id)).one()
    assert signed_in.delete(f"{API}/sources/{source_id}").status_code == 204
    run_pipeline(providers)

    # The conversation ended with its source: a further turn is refused, not re-ingested.
    more = signed_in.post(f"{API}/conversations/{conversation}/turns", json={"text": "More."})
    assert more.status_code == 409 and more.json()["error"]["code"] == "conversation_ended"
    run_pipeline(providers)
    assert chat_rows(account[0]) == (0, 0, 0)
    # A new sitting starts a new conversation, and nothing of the old one is read
    # back into it or into the greeting.
    with user_session(account[0]) as session:
        session.execute(
            update(Conversation)
            .where(Conversation.id == uuid.UUID(conversation))
            .values(summary="An invented summary.", open_threads=["an invented thread"])
        )
    fresh = start(signed_in)
    assert fresh != conversation
    say(signed_in, fresh, "An invented line about the week.")
    assert isinstance(providers.conversation, ScriptedConversationModel)
    shown = [
        block.text + " ".join(message.text for message in request.messages)
        for request in providers.conversation.requests
        if request.purpose == "reply"
        for block in request.system
    ]
    assert shown and not any("invented summary" in text for text in shown)
    with companion_session(account[0]) as session:
        assert "invented thread" not in greeting.build(session).text
