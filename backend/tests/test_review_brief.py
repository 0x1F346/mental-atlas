"""Ljós's standing page follows a source that is deleted or extracted again
(review 2026-12, F-23). Invented text only."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import ProfileBrief
from atlas.db.session import user_session
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_trials import API, OFF, ready_source


def page(user_id: uuid.UUID) -> str:
    with user_session(user_id) as session:
        return session.scalar(select(ProfileBrief.body)) or ""


def test_deleting_a_source_takes_what_it_gave_off_the_page_ljos_is_given(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = ready_source(signed_in, providers)
    assert page(account[0])

    assert signed_in.delete(f"{API}/sources/{source_id}").status_code == 204
    run_pipeline(providers)
    assert page(account[0]) == ""


def test_a_source_extracted_again_under_review_is_off_the_page_until_it_is_committed(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = ready_source(signed_in, providers)
    assert page(account[0])

    modes = dict.fromkeys(OFF, "always")
    assert signed_in.put(f"{API}/settings", json={"review_modes": modes}).status_code == 200
    again = signed_in.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "statements"})
    assert again.status_code == 200, again.status_code
    run_pipeline(providers)
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "needs_review"
    assert page(account[0]) == ""
