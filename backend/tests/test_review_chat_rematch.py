"""A conversation batch sent back to matching is not yet committed (review 2026-12, F-15).

Invented text only.
"""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import Conversation, Run
from atlas.db.session import user_session
from atlas.pipeline import chat
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_chat_batches import (
    commit_review,
    counts,
    pause_passes,
    review_on,
    say,
    start,
    the_source,
)
from tests.test_item_edits import API, done, landmark


def test_a_batch_whose_commit_went_back_to_matching_still_waits_for_the_owner(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    conversation = start(signed_in)
    say(signed_in, conversation, "I felt dread before the review.")
    pause_passes(user_id)
    run_pipeline(providers)

    # A second batch, under review, that reuses a concept of the first.
    review_on(user_id)
    say(signed_in, conversation, "I felt dread again on the way home.")
    pause_passes(user_id)
    run_pipeline(providers)
    with user_session(user_id) as session:
        assert the_source(session).status == "needs_review"
        before = counts(session)["statements"]

    # The owner deletes that concept, then commits: the batch is matched again.
    dread = landmark(signed_in, "dread")
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{dread['id']}"))
    commit_review(user_id, providers)
    with user_session(user_id) as session:
        assert the_source(session).status == "needs_review"
        rematched = session.scalars(select(Run).where(Run.kind == "commit")).all()
        assert any((run.usage or {}).get("rematch") for run in rematched)
        # Nothing of the second batch is written, so it is not committed.
        assert chat.committed_through(session, the_source(session).id) == 1

    # A batch request with nothing new must leave it waiting, not call the source ready.
    with user_session(user_id) as session:
        found = session.get(Conversation, uuid.UUID(conversation))
        assert found is not None
        chat.queue_batch(session, found, delay_seconds=0)
    run_pipeline(providers)
    with user_session(user_id) as session:
        assert the_source(session).status == "needs_review"

    commit_review(user_id, providers)
    with user_session(user_id) as session:
        assert the_source(session).status == "ready"
        assert counts(session)["statements"] > before
