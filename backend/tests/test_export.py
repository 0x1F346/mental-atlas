"""The full export (M19-T1). Invented data only."""

import io
import json
import uuid
import zipfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from atlas.db.models import Base
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import VOCABULARY_VERSION
from atlas.export import archive
from atlas.export.tables import (
    FILE_KEYS,
    LEFT_OUT_COLUMNS,
    NOT_EXPORTED,
    NOT_FILES,
    SELF_REFERENCES,
    exported_tables,
)
from atlas.export.work import snapshot_session
from atlas.providers.base import Providers
from tests.conftest import make_user, run_pipeline
from tests.export_support import (
    BEFORE_NAME,
    DELETED_NAME,
    DERIVED_NAME,
    PAGE,
    RECORDING,
    REJECTED_NAME,
    blobs_of,
    fill_every_table,
)

API = "/api/v1"


def row_counts(owner_engine: Engine, user_id: uuid.UUID) -> dict[str, int]:
    """How many rows of each exported table the user has, deleted rows included."""
    with owner_engine.connect() as connection:
        return {
            table.name: connection.execute(
                text(f"SELECT count(*) FROM {table.name} WHERE user_id = :user_id"),
                {"user_id": user_id},
            ).scalar_one()
            for table in exported_tables()
        }


def write(user_id: uuid.UUID, providers: Providers, tmp_path: Path) -> zipfile.ZipFile:
    path = tmp_path / f"{uuid.uuid4().hex}.zip"
    with snapshot_session(user_id) as session:
        archive.write_full(session, user_id, providers.blobs, path, tmp_path)
    return zipfile.ZipFile(path)


def lines(opened: zipfile.ZipFile, table: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in opened.read(archive.table_path(table)).splitlines()]


def test_every_table_is_exported_or_named_as_left_out() -> None:
    every = {table.name for table in Base.metadata.sorted_tables}
    assert set(NOT_EXPORTED) == {"sessions", "jobs"}
    assert {table.name for table in exported_tables()} == every - set(NOT_EXPORTED)
    assert set(LEFT_OUT_COLUMNS) == {"users"}


def test_every_column_that_names_a_file_is_classified() -> None:
    """A later table that keeps a file must say so here, or its file stays behind."""
    named = {
        f"{table.name}.{column.name}"
        for table in Base.metadata.sorted_tables
        for column in table.columns
        if column.name.endswith("_key")
    }
    carried = {f"{table}.{column}" for table, columns in FILE_KEYS.items() for column in columns}
    assert carried | set(NOT_FILES) == named
    assert not carried & set(NOT_FILES)


def test_every_self_reference_is_known() -> None:
    found = {
        (table.name, column.name)
        for table in exported_tables()
        for column in table.columns
        for key in column.foreign_keys
        if key.column.table is table
    }
    listed = {(table, column) for table, columns in SELF_REFERENCES.items() for column in columns}
    # A user row is its own user, and a restore never inserts one.
    assert found - {("users", "user_id")} == listed


def test_the_fixture_fills_every_exported_table(
    user_id: uuid.UUID, providers: Providers, owner_engine: Engine
) -> None:
    """The export tests stand on this: a table added later must get an invented row."""
    fill_every_table(user_id, providers)
    empty = [name for name, count in row_counts(owner_engine, user_id).items() if count == 0]
    assert empty == []


def test_a_full_export_holds_every_row_and_every_file(
    user_id: uuid.UUID, providers: Providers, owner_engine: Engine, tmp_path: Path
) -> None:
    filled = fill_every_table(user_id, providers)
    other = make_user()
    fill_every_table(other, providers)

    opened = write(user_id, providers, tmp_path)
    manifest = json.loads(opened.read(archive.MANIFEST))
    expected = row_counts(owner_engine, user_id)

    assert manifest["format"] == archive.FORMAT
    assert manifest["kind"] == "full"
    assert manifest["schema_revision"] == archive.schema_revision() != ""
    assert manifest["vocabulary_version"] == VOCABULARY_VERSION
    assert manifest["user_id"] == str(user_id)
    assert {name: entry["rows"] for name, entry in manifest["tables"].items()} == expected
    assert manifest["not_exported"] == NOT_EXPORTED
    for name, count in expected.items():
        rows = lines(opened, name)
        assert len(rows) == count, name
        # Nothing of anyone else's.
        assert {row["user_id"] for row in rows} == {str(user_id)}, name
    assert archive.table_path("sessions") not in opened.namelist()
    assert archive.table_path("jobs") not in opened.namelist()

    # The whole of it: what the owner deleted, a trial's run and a derived item.
    names = {row["name"]: row for row in lines(opened, "nodes")}
    assert names[DELETED_NAME]["deleted_at"] is not None
    assert DERIVED_NAME in names
    assert str(filled.trial_run_id) in {row["id"] for row in lines(opened, "runs")}
    assert any(row["embedding"] for row in lines(opened, "statements"))

    # A credential does not travel.
    (user,) = lines(opened, "users")
    assert "password_hash" not in user and user["email"]

    index = [json.loads(line) for line in opened.read(archive.FILE_INDEX).splitlines()]
    assert {entry["key"] for entry in index} == {
        filled.media_key,
        filled.raw_key,
        filled.page_key,
    }
    assert manifest["files"] == {
        "count": 3,
        "missing": 1,
        "bytes": sum(entry["bytes"] for entry in index),
    }
    assert opened.read(archive.file_path(filled.media_key)) == RECORDING
    assert opened.read(archive.file_path(filled.page_key)) == PAGE
    assert {e["content_type"] for e in index} == {"audio/mpeg", "application/json", "image/png"}
    assert b"version:" in opened.read(archive.VOCABULARY)


def test_the_owners_log_is_in_the_full_export(
    user_id: uuid.UUID, providers: Providers, tmp_path: Path
) -> None:
    fill_every_table(user_id, providers)
    opened = write(user_id, providers, tmp_path)
    decisions = lines(opened, "review_decisions")
    assert REJECTED_NAME in {(row["edited_payload"] or {}).get("name") for row in decisions}
    assert any(row["carried_from"] for row in decisions)
    assert BEFORE_NAME in {(row["before"] or {}).get("name") for row in lines(opened, "item_edits")}


def test_an_export_is_asked_for_written_by_the_worker_and_logged(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    filled = fill_every_table(account[0], providers)
    blobs = blobs_of(providers)

    asked = signed_in.post(f"{API}/exports", json={"kind": "full"})
    assert asked.status_code == 202
    first = asked.json()
    assert (first["status"], first["has_file"], first["download_url"]) == ("queued", False, None)
    again = signed_in.post(f"{API}/exports", json={"kind": "full"})
    assert (again.status_code, again.json()["error"]["code"]) == (409, "export_in_progress")

    run_pipeline(providers)
    done = signed_in.get(f"{API}/exports/{first['id']}").json()
    assert (done["status"], done["error"], done["has_file"]) == ("done", None, True)
    key = done["download_url"].removeprefix("memory://download/").split("?")[0]
    assert key.startswith(f"exports/{account[0]}/{first['id']}/mental-atlas-")
    data, content_type = blobs.objects[key]
    assert content_type == "application/zip" and done["bytes"] == len(data)
    opened = zipfile.ZipFile(io.BytesIO(data))
    assert opened.read(archive.file_path(filled.media_key)) == RECORDING
    # The export in the making is itself a row of the log it holds.
    assert first["id"] in {row["id"] for row in lines(opened, "exports")}

    # A later export takes the earlier one's place: one full copy is kept, not two.
    second = signed_in.post(f"{API}/exports", json={"kind": "full"}).json()
    run_pipeline(providers)
    assert key not in blobs.objects
    listed = signed_in.get(f"{API}/exports").json()
    assert [row["id"] for row in listed[:2]] == [second["id"], first["id"]]
    assert [row["has_file"] for row in listed[:2]] == [True, False]
    assert all(row["download_url"] is None for row in listed)
    assert signed_in.get(f"{API}/exports/{first['id']}").json()["download_url"] is None
    assert signed_in.get(f"{API}/exports/{uuid.uuid4()}").status_code == 404


def test_an_export_that_cannot_be_written_says_so(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    asked = signed_in.post(f"{API}/exports", json={"kind": "full"}).json()

    def broken(path: Path, key: str, content_type: str) -> None:
        raise OSError("storage is down")

    blobs_of(providers).upload_from = broken  # type: ignore[method-assign]
    with user_session(account[0]) as session:
        session.execute(text("UPDATE jobs SET attempts = 99 WHERE status = 'queued'"))
    run_pipeline(providers)
    failed = signed_in.get(f"{API}/exports/{asked['id']}").json()
    assert (failed["status"], failed["error"], failed["has_file"]) == (
        "failed",
        "unexpected_error",
        False,
    )
    # A failed one does not stand in the way of the next.
    assert signed_in.post(f"{API}/exports", json={"kind": "full"}).status_code == 202
