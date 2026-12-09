"""Committing a source a second time after "extract again" (review 2026-12).

Invented fixtures only.
"""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.live import all_rows
from atlas.db.models import Statement
from atlas.db.session import user_session
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_review_api import API, decide, upload


def window(client: TestClient, source_id: str) -> dict[str, Any]:
    doc: dict[str, Any] = client.get(f"{API}/sources/{source_id}/review").json()
    return doc


def commit(client: TestClient, providers: Providers, source_id: str) -> str:
    done = client.post(f"{API}/sources/{source_id}/review/bulk", json={}).json()
    assert done["can_commit"], done
    assert client.post(f"{API}/sources/{source_id}/review/commit").status_code == 200
    run_pipeline(providers)
    return str(client.get(f"{API}/sources/{source_id}").json()["status"])


def again(client: TestClient, providers: Providers, source_id: str) -> None:
    sent = client.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "concepts"})
    assert sent.status_code == 200, sent.text
    run_pipeline(providers)


def live_statements(user_id: uuid.UUID) -> set[str]:
    with user_session(user_id) as session:
        return {str(row) for row in session.scalars(select(Statement.id))}


def test_a_statement_rejected_the_first_time_can_be_approved_the_second(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    first = window(signed_in, source_id)["statements"][0]
    decide(signed_in, source_id, first["key"], verdict="rejected")
    assert commit(signed_in, providers, source_id) == "ready"
    written = live_statements(account[0])
    assert written

    again(signed_in, providers, source_id)
    doc = window(signed_in, source_id)
    for statement in doc["statements"]:
        decide(signed_in, source_id, statement["key"], verdict="approved")
    assert commit(signed_in, providers, source_id) == "ready"
    assert len(live_statements(account[0])) == len(written) + 1


def test_a_statement_written_the_first_time_can_be_rejected_the_second(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    assert commit(signed_in, providers, source_id) == "ready"
    written = live_statements(account[0])

    again(signed_in, providers, source_id)
    first = window(signed_in, source_id)["statements"][0]
    decide(signed_in, source_id, first["key"], verdict="rejected")
    assert commit(signed_in, providers, source_id) == "ready"
    assert len(live_statements(account[0])) == len(written) - 1
    with user_session(account[0]) as session:
        # Rejected in review is not the same as deleted by hand: nothing lingers.
        every = session.scalars(all_rows(select(Statement.id))).all()
        assert len(every) == len(written) - 1
