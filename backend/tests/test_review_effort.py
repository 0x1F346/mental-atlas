"""A run that waits for review records its effort like any other (review 2026-12, F-57)."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import Run
from atlas.db.session import user_session
from atlas.providers.base import Providers
from tests.test_trials import ready_source


def concepts_effort(user_id: uuid.UUID, source_id: str) -> str | None:
    with user_session(user_id) as session:
        return session.scalars(
            select(Run.effort).where(
                Run.source_id == uuid.UUID(source_id),
                Run.kind == "concepts",
                Run.status == "succeeded",
            )
        ).one()


def test_the_effort_of_a_concepts_run_is_kept_when_the_source_waits_for_review(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    straight = concepts_effort(account[0], ready_source(signed_in, providers))
    waiting = concepts_effort(account[0], ready_source(signed_in, providers, review=True))
    assert straight is not None
    assert waiting == straight
