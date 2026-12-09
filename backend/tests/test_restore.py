"""Restore into an empty space, and the round trip (M19-T2). Invented data only."""

import json
import uuid
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.dialects.postgresql import JSONB

from atlas.db.session import user_session
from atlas.export import archive, restore
from atlas.export.errors import Refused
from atlas.export.tables import exported_tables
from atlas.export.work import snapshot_session
from atlas.providers.base import Providers
from tests.conftest import make_user, run_pipeline
from tests.export_support import PAGE, RECORDING, blobs_of, fill_every_table
from tests.test_export import row_counts


def write(user_id: uuid.UUID, providers: Providers, tmp_path: Path) -> Path:
    path = tmp_path / f"{uuid.uuid4().hex}.zip"
    with snapshot_session(user_id) as session:
        archive.write_full(session, user_id, providers.blobs, path, tmp_path)
    return path


def moved_out(user_id: uuid.UUID, providers: Providers, tmp_path: Path) -> Path:
    """Export a user's space and then empty it, as if the archive were all that is left.
    An archive keeps every row's id, so it goes back into a database that no longer
    holds those rows: another instance, or this one once it has been emptied."""
    path = write(user_id, providers, tmp_path)
    with user_session(user_id) as session:
        restore.clear(session)
    return path


def restore_into(
    user_id: uuid.UUID, path: Path, providers: Providers, tmp_path: Path
) -> dict[str, Any]:
    with user_session(user_id) as session:
        return restore.restore(session, user_id, path, providers.blobs, tmp_path)


def changed(path: Path, change: Callable[[str, bytes], bytes | None]) -> Path:
    """A copy of an archive with each entry passed through `change` (None drops it)."""
    out = path.with_name(f"{uuid.uuid4().hex}.zip")
    with zipfile.ZipFile(path) as before, zipfile.ZipFile(out, "w") as after:
        for name in before.namelist():
            data = change(name, before.read(name))
            if data is not None:
                after.writestr(name, data)
    return out


def test_an_export_restores_into_an_empty_space_with_matching_rows(
    user_id: uuid.UUID, providers: Providers, owner_engine: Engine, tmp_path: Path
) -> None:
    """The exit of M19: every table, the same number of rows, and the same rows."""
    filled = fill_every_table(user_id, providers)
    original = row_counts(owner_engine, user_id)
    assert all(original.values())
    empty_json = _empty_json(owner_engine, user_id)
    path = moved_out(user_id, providers, tmp_path)
    blobs = blobs_of(providers)
    before = set(blobs.objects)
    put = len(blobs.objects)

    target = make_user()
    counts = restore_into(target, path, providers, tmp_path)

    assert row_counts(owner_engine, target) == original
    assert counts == {"tables": original, "files": 3}

    with zipfile.ZipFile(path) as first:
        assert archive.JSON_NULL in first.read(archive.table_path("evidence")).decode()

    # Not only as many rows: the same rows. A second export, from the space restored
    # into, says what the first one said, but for the user and where the files are kept.
    again = write(target, providers, tmp_path)
    with zipfile.ZipFile(path) as first, zipfile.ZipFile(again) as second:
        for table in exported_tables():
            if table.name == "users":
                continue
            name = archive.table_path(table.name)
            expected = first.read(name).decode().replace(str(user_id), str(target))
            assert second.read(name).decode() == expected, table.name
        assert second.read(archive.FILE_INDEX).decode() == first.read(
            archive.FILE_INDEX
        ).decode().replace(str(user_id), str(target))
        # The account is the instance's own.
        (account,) = [json.loads(line) for line in second.read("tables/users.jsonl").splitlines()]
        assert account["id"] == str(target)

    # The files are there under the new user's keys, and the first user's are untouched.
    def moved(key: str) -> str:
        return key.replace(str(user_id), str(target))

    assert blobs.objects[moved(filled.media_key)] == (RECORDING, "audio/mpeg")
    assert blobs.objects[moved(filled.page_key)] == (PAGE, "image/png")
    assert moved(filled.raw_key) in blobs.objects
    assert moved(filled.missing_key) not in blobs.objects
    assert set(blobs.objects) - before == {
        moved(key) for key in (filled.media_key, filled.raw_key, filled.page_key)
    }
    assert len(blobs.objects) == put + 3

    # An empty JSON column came back empty, not as the JSON value null.
    assert _empty_json(owner_engine, target) == empty_json
    assert any(empty_json.values())
    with owner_engine.connect() as connection:
        # Nothing was started: a restore queues no work, so it calls no provider.
        jobs = connection.execute(
            text("SELECT count(*) FROM jobs WHERE user_id = :u"), {"u": target}
        ).scalar_one()
        assert jobs == 0


def _empty_json(owner_engine: Engine, user_id: uuid.UUID) -> dict[str, int]:
    """For each JSON column, how many of the user's rows have nothing in it."""
    with owner_engine.connect() as connection:
        return {
            f"{table.name}.{column.name}": connection.execute(
                text(
                    f'SELECT count(*) FROM {table.name} WHERE user_id = :u AND "{column.name}" IS NULL'
                ),
                {"u": user_id},
            ).scalar_one()
            for table in exported_tables()
            for column in table.columns
            if isinstance(column.type, JSONB)
        }


def test_what_was_restored_can_be_read_as_before(
    user_id: uuid.UUID, providers: Providers, tmp_path: Path
) -> None:
    """The ordinary reads see the restored atlas as they saw the original: deleted and
    derived rows are hidden again, and a concept merged away still points at its target."""
    from sqlalchemy import select

    from atlas.db.live import all_rows
    from atlas.db.models import Node
    from tests.export_support import DELETED_NAME, DERIVED_NAME, MERGED_NAME

    def names(owner: uuid.UUID) -> tuple[set[str], set[str]]:
        with user_session(owner) as session:
            return set(session.scalars(select(Node.name))), set(
                session.scalars(all_rows(select(Node.name)))
            )

    fill_every_table(user_id, providers)
    before = names(user_id)
    target = make_user()
    restore_into(target, moved_out(user_id, providers, tmp_path), providers, tmp_path)

    live, every = names(target)
    assert (live, every) == before
    assert DELETED_NAME not in live and DELETED_NAME in every
    assert DERIVED_NAME not in every
    with user_session(target) as session:
        merged = session.scalars(select(Node).where(Node.name == MERGED_NAME)).one()
        assert merged.merged_into_id is not None
        assert session.get(Node, merged.merged_into_id) is not None


def test_a_space_that_holds_something_is_not_restored_into(
    user_id: uuid.UUID, other_user_id: uuid.UUID, providers: Providers, owner_engine: Engine,
    tmp_path: Path,
) -> None:  # fmt: skip
    fill_every_table(user_id, providers)
    fill_every_table(other_user_id, providers)
    path = write(user_id, providers, tmp_path)
    before = row_counts(owner_engine, other_user_id)
    with user_session(other_user_id) as session:
        assert "sources" in restore.holds(session)
    with pytest.raises(Refused) as refused:
        restore_into(other_user_id, path, providers, tmp_path)
    assert refused.value.code == "not_empty"
    assert row_counts(owner_engine, other_user_id) == before


def test_a_new_space_holds_nothing(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        assert restore.holds(session) == []


def _manifest(edit: Callable[[dict[str, Any]], None]) -> Callable[[str, bytes], bytes | None]:
    def change(name: str, data: bytes) -> bytes | None:
        if name != archive.MANIFEST:
            return data
        manifest = json.loads(data)
        edit(manifest)
        return json.dumps(manifest).encode()

    return change


def _drop_a_statement(name: str, data: bytes) -> bytes | None:
    if name != archive.table_path("check_ins"):
        return data
    return b"".join(data.splitlines(keepends=True)[1:])


@pytest.mark.parametrize(
    ("change", "code"),
    [
        (_manifest(lambda m: m.update(schema_revision="0001")), "schema_mismatch"),
        (_manifest(lambda m: m.update(vocabulary_version=1)), "vocabulary_mismatch"),
        (_manifest(lambda m: m.update(format="something-else")), "not_an_archive"),
        (_manifest(lambda m: m.update(format_version=99)), "archive_format_unknown"),
        (_manifest(lambda m: m.update(kind="curated")), "archive_not_full"),
        (_manifest(lambda m: m["tables"].pop("check_ins")), "schema_mismatch"),
        (lambda name, data: None if name == archive.MANIFEST else data, "not_an_archive"),
        (
            lambda name, data: None if name == archive.table_path("sources") else data,
            "archive_incomplete",
        ),
        (_drop_a_statement, "archive_incomplete"),
        (lambda name, data: None if name.startswith("files/") else data, "archive_incomplete"),
    ],
)
def test_an_archive_that_does_not_fit_is_refused_and_nothing_is_changed(
    change: Callable[[str, bytes], bytes | None], code: str, user_id: uuid.UUID,
    providers: Providers, owner_engine: Engine, tmp_path: Path,
) -> None:  # fmt: skip
    fill_every_table(user_id, providers)
    path = changed(moved_out(user_id, providers, tmp_path), change)
    target = make_user()
    before = row_counts(owner_engine, target)
    with pytest.raises(Refused) as refused:
        restore_into(target, path, providers, tmp_path)
    assert refused.value.code == code
    assert row_counts(owner_engine, target) == before


def test_rows_this_database_still_holds_are_not_written_twice(
    user_id: uuid.UUID, providers: Providers, owner_engine: Engine, tmp_path: Path
) -> None:
    """An archive goes back with its ids. While the space it came from is still here,
    restoring it for another user is refused, and neither space is changed."""
    fill_every_table(user_id, providers)
    path = write(user_id, providers, tmp_path)
    target = make_user()
    before = row_counts(owner_engine, user_id), row_counts(owner_engine, target)
    with pytest.raises(Refused) as refused:
        restore_into(target, path, providers, tmp_path)
    assert refused.value.code == "archive_conflicts"
    assert (row_counts(owner_engine, user_id), row_counts(owner_engine, target)) == before


def test_a_file_that_is_no_archive_is_refused(
    user_id: uuid.UUID, providers: Providers, tmp_path: Path
) -> None:
    path = tmp_path / "not.zip"
    path.write_bytes(b"an invented file that is not an archive")
    with pytest.raises(Refused) as refused:
        restore_into(user_id, path, providers, tmp_path)
    assert refused.value.code == "not_an_archive"


# --- Through the API and the worker ---------------------------------------------

API = "/api/v1"


def _upload_key(url: str) -> str:
    return url.removeprefix("memory://upload/").split("?")[0]


def test_an_export_is_uploaded_and_restored_by_the_worker(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str],
    owner_engine: Engine, tmp_path: Path,
) -> None:  # fmt: skip
    source = make_user()
    filled = fill_every_table(source, providers)
    original = row_counts(owner_engine, source)
    path = moved_out(source, providers, tmp_path)
    blobs = blobs_of(providers)

    begun = signed_in.post(f"{API}/imports")
    assert begun.status_code == 201
    body = begun.json()
    assert body["upload"]["headers"] == {"Content-Type": "application/zip"}
    key = _upload_key(body["upload"]["url"])
    assert key == f"imports/{account[0]}/{body['id']}.zip"

    # Nothing is queued until the file is there.
    early = signed_in.post(f"{API}/imports/{body['id']}/complete")
    assert (early.status_code, early.json()["error"]["code"]) == (409, "upload_missing")

    blobs.put(key, path.read_bytes(), "application/zip")
    queued = signed_in.post(f"{API}/imports/{body['id']}/complete")
    assert queued.status_code == 202
    twice = signed_in.post(f"{API}/imports/{body['id']}/complete")
    assert (twice.status_code, twice.json()["error"]["code"]) == (409, "restore_in_progress")

    run_pipeline(providers)
    job = signed_in.get(f"{API}/jobs/{queued.json()['id']}").json()
    assert (job["status"], job["error"]) == ("succeeded", None)
    assert row_counts(owner_engine, account[0]) == original
    # The uploaded copy is gone, and the files it carried are the user's now.
    assert key not in blobs.objects
    assert blobs.objects[filled.media_key.replace(str(source), str(account[0]))][0] == RECORDING
    # What the owner sees is the restored space.
    titles = [row["title"] for row in signed_in.get(f"{API}/sources").json()]
    assert len(titles) == 1
    assert len(signed_in.get(f"{API}/map").json()["landmarks"]) > 5
    # And nothing else was set going: only the restore itself was ever queued.
    with owner_engine.connect() as connection:
        jobs = connection.execute(
            text("SELECT count(*) FROM jobs WHERE user_id = :u"), {"u": account[0]}
        ).scalar_one()
    assert jobs == 1

    # It is full now, so a second restore is refused at the door.
    full = signed_in.post(f"{API}/imports")
    assert (full.status_code, full.json()["error"]["code"]) == (409, "not_empty")


def test_a_refused_restore_says_why_and_keeps_no_copy(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str],
    owner_engine: Engine,
) -> None:  # fmt: skip
    blobs = blobs_of(providers)
    before = row_counts(owner_engine, account[0])
    body = signed_in.post(f"{API}/imports").json()
    key = _upload_key(body["upload"]["url"])
    blobs.put(key, b"an invented file that is not an archive", "application/zip")
    queued = signed_in.post(f"{API}/imports/{body['id']}/complete").json()
    run_pipeline(providers)
    job = signed_in.get(f"{API}/jobs/{queued['id']}").json()
    assert (job["status"], job["error"]) == ("failed", "not_an_archive")
    assert key not in blobs.objects
    assert row_counts(owner_engine, account[0]) == before
