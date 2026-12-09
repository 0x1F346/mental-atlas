"""Delete everything (M19-T4). Invented data only."""

import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text

from atlas.db.models import LifeArea, Node
from atlas.db.session import user_session
from atlas.export import erase, restore
from atlas.providers.base import Providers
from tests.conftest import PASSWORD, make_user, run_pipeline
from tests.export_support import blobs_of, fill_every_table
from tests.test_export import row_counts
from tests.test_restore import restore_into, write

API = "/api/v1"
# What a space that holds nothing has: the account, six life areas and the owner's own node.
EMPTY = {"users": 1, "life_areas": 6, "nodes": 1}


def left(owner_engine: Engine, user_id: uuid.UUID) -> dict[str, int]:
    return {name: count for name, count in row_counts(owner_engine, user_id).items() if count}


def ask(client: TestClient, password: str = PASSWORD) -> tuple[int, dict[str, str]]:
    """Ask for everything to be deleted: the status, and the job or the error."""
    response = client.post(f"{API}/delete-everything", json={"password": password})
    body = response.json()
    return response.status_code, body if response.status_code < 400 else body["error"]


def test_deleting_everything_leaves_an_empty_space_and_the_account(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str],
    owner_engine: Engine,
) -> None:  # fmt: skip
    filled = fill_every_table(account[0], providers)
    # An archive of an earlier export is a file of the space too.
    export = signed_in.post(f"{API}/exports", json={"kind": "full"}).json()
    run_pipeline(providers)
    blobs = blobs_of(providers)
    mine = [key for key in blobs.objects if str(account[0]) in key]
    assert len(mine) == 4 and filled.media_key in mine
    assert signed_in.get(f"{API}/exports/{export['id']}").json()["has_file"]
    # Work that is waiting goes with the rest.
    signed_in.post(f"{API}/exports", json={"kind": "curated", "profile": "whole_map"})

    other = make_user()
    theirs = fill_every_table(other, providers)
    others_rows = row_counts(owner_engine, other)

    status, queued = ask(signed_in)
    assert status == 202
    status, again = ask(signed_in)
    assert (status, again["code"]) == (409, "erase_in_progress")
    run_pipeline(providers)

    job = signed_in.get(f"{API}/jobs/{queued['id']}").json()
    assert (job["status"], job["error"]) == ("succeeded", None)
    assert left(owner_engine, account[0]) == EMPTY
    assert [key for key in blobs.objects if str(account[0]) in key] == []
    with owner_engine.connect() as connection:
        jobs = connection.execute(
            text("SELECT stage, status FROM jobs WHERE user_id = :u"), {"u": account[0]}
        ).all()
    assert [tuple(row) for row in jobs] == [("item", "succeeded")]

    # Nobody else's space was touched.
    assert row_counts(owner_engine, other) == others_rows
    assert theirs.media_key in blobs.objects

    # The owner is still signed in, to a space that works and holds nothing.
    assert signed_in.get(f"{API}/auth/me").status_code == 200
    assert signed_in.get(f"{API}/sources").json() == []
    assert signed_in.get(f"{API}/exports").json() == []
    # As in a new space, nothing is placed on the map yet.
    assert signed_in.get(f"{API}/map").json()["landmarks"] == []
    assert signed_in.get(f"{API}/home").status_code == 200
    with user_session(account[0]) as session:
        assert restore.holds(session) == []
        assert len(session.scalars(select(LifeArea)).all()) == 6
        (me,) = session.scalars(select(Node)).all()
        assert me.is_system and me.life_area_id is not None


def test_the_password_is_asked_for_again(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str],
    owner_engine: Engine,
) -> None:  # fmt: skip
    fill_every_table(account[0], providers)
    before = row_counts(owner_engine, account[0])
    status, error = ask(signed_in, "not-the-password")
    assert (status, error["code"]) == (403, "wrong_password")
    assert signed_in.post(f"{API}/delete-everything", json={}).status_code == 422
    assert run_pipeline(providers) == 0
    assert row_counts(owner_engine, account[0]) == before


def test_guessing_the_password_is_slowed_down(signed_in: TestClient) -> None:
    codes = [ask(signed_in, "a-wrong-guess")[1]["code"] for _ in range(6)]
    assert codes[:5] == ["wrong_password"] * 5
    assert codes[5] == "too_many_attempts"


def test_an_export_goes_back_into_the_space_it_was_deleted_from(
    user_id: uuid.UUID, providers: Providers, owner_engine: Engine, tmp_path: Path
) -> None:
    """Export, delete everything, restore: the same user, the same instance."""
    filled = fill_every_table(user_id, providers)
    before = row_counts(owner_engine, user_id)
    path = write(user_id, providers, tmp_path)
    blobs = blobs_of(providers)

    with user_session(user_id) as session:
        counts = erase.erase(session, user_id, blobs, uuid.uuid4())
    # Four files are named by rows; one of them never arrived.
    assert counts["files"] == 4 and counts["rows"] > 100
    assert left(owner_engine, user_id) == EMPTY
    assert filled.media_key not in blobs.objects

    restore_into(user_id, path, providers, tmp_path)
    assert row_counts(owner_engine, user_id) == before
    assert filled.media_key in blobs.objects and filled.page_key in blobs.objects


def test_every_file_the_space_keeps_is_found(user_id: uuid.UUID, providers: Providers) -> None:
    filled = fill_every_table(user_id, providers)
    with user_session(user_id) as session:
        keys = erase.file_keys(session)
    # A file a row names is deleted whether or not it ever arrived.
    assert set(keys) == {filled.media_key, filled.raw_key, filled.page_key, filled.missing_key}
