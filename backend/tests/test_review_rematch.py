"""A commit matches again when a concept it reuses was merged away (review 2026-12, F-11).

Invented fixtures only.
"""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.db.live import all_rows
from atlas.db.models import Evidence, Node
from atlas.db.session import user_session
from atlas.providers.base import Providers
from tests.test_item_edits import API, done, landmark
from tests.test_review_api import upload
from tests.test_review_recommit import commit


def test_a_concept_merged_away_while_a_source_waits_sends_it_back_to_matching(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    first = upload(signed_in, providers, account[0], "session_one")
    assert commit(signed_in, providers, first) == "ready"
    second = upload(signed_in, providers, account[0], "session_two")
    assert signed_in.get(f"{API}/sources/{second}").json()["status"] == "needs_review"

    # Both people are reused by the waiting proposal. The owner folds one into the other.
    dana, father = landmark(signed_in, "Dana"), landmark(signed_in, "my father")
    merge = signed_in.post(f"{API}/nodes/{dana['id']}/merge", json={"into": father["id"]})
    done(signed_in, providers, merge)

    # The proposal the owner approved named a concept that no longer stands: it is
    # matched again and comes back for review, and nothing of it is written meanwhile.
    assert commit(signed_in, providers, second) == "needs_review"
    with user_session(account[0]) as session:
        onto_gone = session.scalar(
            all_rows(
                select(func.count())
                .select_from(Evidence)
                .join(Node, Node.id == Evidence.target_id)
                .where(Evidence.target_kind == "node", Node.state != "active")
            )
        )
        assert onto_gone == 0
    # Committed now, it is written onto concepts that stand.
    assert commit(signed_in, providers, second) == "ready"
