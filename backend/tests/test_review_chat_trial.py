"""A trial used on a conversation keeps the conversation's batches (review 2026-12, F-16).

Invented text only.
"""

import uuid

from fastapi.testclient import TestClient

from atlas.db.models import Conversation
from atlas.db.session import user_session
from atlas.pipeline import chat
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_chat_batches import counts, pause_passes, say, start, the_source
from tests.test_item_edits import API
from tests.test_trials import start as start_trial


def two_batches(client: TestClient, providers: Providers, user_id: uuid.UUID) -> tuple[str, str]:
    conversation = start(client)
    say(client, conversation, "I felt dread before the review.")
    pause_passes(user_id)
    run_pipeline(providers)
    say(client, conversation, "Dana is my manager. I went for a run and felt calm.")
    pause_passes(user_id)
    run_pipeline(providers)
    with user_session(user_id) as session:
        source = the_source(session)
        assert source.status == "ready" and chat.committed_through(session, source.id) == 2
        return conversation, str(source.id)


def test_a_promoted_trial_on_a_conversation_is_not_extracted_again_by_the_next_batch(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    conversation, source_id = two_batches(signed_in, providers, user_id)
    trial = start_trial(signed_in, source_id)
    run_pipeline(providers)
    promoted = signed_in.post(f"{API}/trials/{trial['id']}/promote")
    assert promoted.status_code == 200, promoted.status_code
    run_pipeline(providers)
    with user_session(user_id) as session:
        source = the_source(session)
        assert source.status == "ready"
        # Both turns count as committed, so the next batch starts after them.
        assert chat.committed_through(session, source.id) == 2
        after = counts(session)
        assert after["statements"] >= 1

    # The next batch request finds nothing new, and writes nothing a second time.
    with user_session(user_id) as session:
        found = session.get(Conversation, uuid.UUID(conversation))
        assert found is not None
        chat.queue_batch(session, found, delay_seconds=0)
    run_pipeline(providers)
    with user_session(user_id) as session:
        assert counts(session) == after and the_source(session).status == "ready"


def test_a_trial_older_than_the_conversations_last_turn_is_refused(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    conversation, source_id = two_batches(signed_in, providers, user_id)
    trial = start_trial(signed_in, source_id)
    run_pipeline(providers)
    say(signed_in, conversation, "I slept badly on Tuesday.")
    pause_passes(user_id)
    run_pipeline(providers)
    with user_session(user_id) as session:
        before = counts(session)

    refused = signed_in.post(f"{API}/trials/{trial['id']}/promote")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "source_changed"
    with user_session(user_id) as session:
        assert counts(session) == before
