"""A purged statement stays gone (review 2026-12). Invented fixtures only."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.live import all_rows
from atlas.db.models import Statement
from atlas.db.session import user_session
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_item_edits import API, committed, done, landmark
from tests.test_review_recommit import again, live_statements


def test_a_purged_statement_does_not_come_back_when_the_source_is_extracted_again(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = str(committed(providers, account[0]))
    dread = landmark(signed_in, "dread")
    evidence = signed_in.get(f"{API}/nodes/{dread['id']}/evidence").json()["items"]
    statement_id = evidence[0]["statement_id"]
    before = live_statements(account[0])
    done(signed_in, providers, signed_in.delete(f"{API}/statements/{statement_id}"))
    purge = signed_in.post(f"{API}/deleted/purge")
    assert purge.status_code == 202
    run_pipeline(providers)

    again(signed_in, providers, source_id)
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "ready"
    assert live_statements(account[0]) == before - {statement_id}
    with user_session(account[0]) as session:
        assert (
            session.scalars(all_rows(select(Statement.id))).all().count(uuid.UUID(statement_id))
            == 0
        )
