"""The owner's edit log outlives the source that first named a concept (review 2026-12).

Invented fixtures only.
"""

import uuid

from fastapi.testclient import TestClient

from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_item_edits import API, committed, done, landmark


def test_the_history_of_a_surviving_concept_is_kept_when_its_first_source_is_deleted(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    first = committed(providers, account[0], "session_one")
    committed(providers, account[0], "session_two")
    dana = landmark(signed_in, "Dana")
    renamed = signed_in.patch(
        f"{API}/nodes/{dana['id']}", json={"changes": {"name": "Dana, my manager"}}
    )
    done(signed_in, providers, renamed)
    assert len(signed_in.get(f"{API}/nodes/{dana['id']}/history").json()) == 1

    assert signed_in.delete(f"{API}/sources/{first}").status_code == 204
    run_pipeline(providers)

    # The concept is still on the map under the owner's name for it, with its history.
    kept = landmark(signed_in, "Dana, my manager")
    assert kept["id"] == dana["id"]
    history = signed_in.get(f"{API}/nodes/{dana['id']}/history").json()
    assert [entry["action"] for entry in history] == ["edit"]
