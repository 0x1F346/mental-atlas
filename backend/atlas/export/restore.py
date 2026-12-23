"""Restore a full export into an empty space (M19-T2).

Every row goes back with the id it had, so everything that points at it still does.
Three things differ from the archive: each row belongs to the user restored into,
a file's key names that user, and the instance keeps its own account (the archive
carries no credential). Nothing is queued and no provider is called: what was
derived comes back as it was.

It is all or nothing. A count that does not match the manifest refuses the restore,
and the transaction is rolled back.
"""

import io
import json
import shutil
import uuid
import zipfile
from collections.abc import Iterator
from itertools import batched
from pathlib import Path
from typing import Any

from sqlalchemy import Table, bindparam, delete, insert, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from atlas.domain.generated.vocabulary import VOCABULARY_VERSION
from atlas.export import archive, codec
from atlas.export.errors import Refused
from atlas.export.tables import (
    FILE_KEYS,
    FLAGS,
    SELF_REFERENCES,
    SOFT_DELETED_ROWS,
    exported_columns,
    exported_tables,
)
from atlas.providers.base import BlobStore

USERS = "users"
# Tables that a space holding nothing of the owner's may still have rows in: what
# every user starts with, what the worker derives, and the log of exports. In `nodes`
# only the rows the system made count as nothing.
SEEDED = frozenset(
    {
        USERS,
        "life_areas",
        "nodes",
        "user_settings",
        "map_layouts",
        "map_positions",
        "companion_state",
        "profile_briefs",
        "question_candidates",
        "exports",
        # Made the first time the owner opens the space (M28); the archive's replace them.
        "schedules",
        # The frameworks' starting terms, made the first time the map is opened (M29).
        "overlay_labels",
    }
)
# A file key in the archive that is not carried: its file is not in the archive.
NOT_CARRIED = {"exports": ("file_key",)}
DEFAULT_MIME = "application/octet-stream"


def holds(session: Session) -> list[str]:
    """The tables in which this space holds something of the owner's. Empty: it is
    an empty space, and a restore may fill it."""
    found = []
    for table in exported_tables():
        if table.name == "nodes":
            where = [table.c.is_system.is_(False)]
        elif table.name in SEEDED:
            continue
        else:
            where = []
        if archive.count(session, table, *where):
            found.append(table.name)
    return found


def clear(session: Session) -> dict[str, int]:
    """Remove every row of every exported table but the user's own. Returns how many."""
    removed = {}
    for table in reversed(exported_tables()):
        if table.name != USERS:
            removed[table.name] = session.execute(delete(table)).rowcount  # type: ignore[attr-defined]
    return removed


def read_manifest(opened: zipfile.ZipFile) -> dict[str, Any]:
    """The manifest of a full export this code can restore, or a refusal."""
    try:
        manifest = json.loads(opened.read(archive.MANIFEST))
    except (KeyError, ValueError):
        raise Refused("not_an_archive") from None
    if not isinstance(manifest, dict) or manifest.get("format") != archive.FORMAT:
        raise Refused("not_an_archive")
    if manifest.get("format_version") != archive.FORMAT_VERSION:
        raise Refused("archive_format_unknown")
    if manifest.get("kind") != "full":
        raise Refused("archive_not_full")
    # Rows are written back as they are, so they must fit the tables as they are.
    if manifest.get("schema_revision") != archive.schema_revision():
        raise Refused("schema_mismatch")
    if manifest.get("vocabulary_version") != VOCABULARY_VERSION:
        raise Refused("vocabulary_mismatch")
    if set(manifest.get("tables", {})) != {table.name for table in exported_tables()}:
        raise Refused("schema_mismatch")
    return manifest


def _lines(opened: zipfile.ZipFile, name: str) -> Iterator[dict[str, Any]]:
    try:
        raw = opened.open(name)
    except KeyError:
        raise Refused("archive_incomplete") from None
    with raw, io.TextIOWrapper(raw, encoding="utf-8") as text:
        for line in text:
            if line.strip():
                yield json.loads(line)


def _insert_table(
    session: Session, opened: zipfile.ZipFile, table: Table, user_id: uuid.UUID, rekey: Any
) -> int:
    columns = {name: table.c[name] for name, _ in exported_columns(table)}
    later = SELF_REFERENCES.get(table.name, ())
    dropped = NOT_CARRIED.get(table.name, ())
    json_names = {name for name, column in columns.items() if isinstance(column.type, JSONB)}
    # A JSON column that held nothing goes back holding nothing; one that held the JSON
    # value null is marked in its line, and goes back as that.
    statement = insert(table).values(
        {name: bindparam(name, type_=JSONB(none_as_null=True)) for name in json_names}
    )
    deferred: list[tuple[uuid.UUID, str, uuid.UUID]] = []
    count = 0
    for chunk in batched(_lines(opened, archive.table_path(table.name)), archive.BATCH):
        rows = []
        for line in chunk:
            json_null = line.pop(archive.JSON_NULL, [])
            if set(line) != set(columns) or not set(json_null) <= json_names:
                raise Refused("schema_mismatch")
            row = {name: codec.decode(column, line[name]) for name, column in columns.items()}
            for name in json_null:
                row[name] = JSONB.NULL
            row["user_id"] = user_id
            for name in FILE_KEYS.get(table.name, ()):
                row[name] = rekey(row[name])
            for name in dropped:
                row[name] = None
            for name in later:
                if row[name] is not None:
                    deferred.append((row["id"], name, row[name]))
                    row[name] = None
            rows.append(row)
        session.execute(statement, rows)
        count += len(rows)
    for row_id, name, value in deferred:
        session.execute(update(table).where(table.c.id == row_id).values({name: value}))
    return count


def restore(
    session: Session, user_id: uuid.UUID, path: Path, blobs: BlobStore, workdir: Path
) -> dict[str, Any]:
    """Fill the empty space of `user_id` from the archive at `path`. Returns counts."""
    try:
        opened = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        raise Refused("not_an_archive") from None
    with opened:
        manifest = read_manifest(opened)
        if holds(session):
            raise Refused("not_empty")
        try:
            (archived_user,) = _lines(opened, archive.table_path(USERS))
            was = str(uuid.UUID(archived_user["id"]))
        except (ValueError, KeyError, TypeError):
            raise Refused("archive_incomplete") from None

        def rekey(key: str | None) -> str | None:
            return key.replace(was, str(user_id)) if key else key

        clear(session)
        counts = {USERS: 1}
        try:
            for table in exported_tables():
                if table.name != USERS:
                    counts[table.name] = _insert_table(session, opened, table, user_id, rekey)
            session.flush()
        except IntegrityError:
            # A row that points at nothing, or an id this database already holds: the
            # archive was changed by hand, or its rows are still here under another user.
            raise Refused("archive_conflicts") from None

        expected = {name: entry.get("rows") for name, entry in manifest["tables"].items()}
        stored = {
            table.name: archive.count(session, table)
            for table in exported_tables()
            if table.name != USERS
        }
        if counts != expected or stored != {n: c for n, c in expected.items() if n != USERS}:
            raise Refused("archive_incomplete")
        # What the owner had deleted is still deleted: as many such rows as the manifest says.
        for table in exported_tables():
            if SOFT_DELETED_ROWS not in FLAGS.get(table.name, ()):
                continue
            still_deleted = archive.count(session, table, table.c.deleted_at.is_not(None))
            if still_deleted != manifest["tables"][table.name].get("deleted_rows"):
                raise Refused("archive_incomplete")

        files = 0
        scratch = workdir / "file"
        for entry in _lines(opened, archive.FILE_INDEX):
            try:
                source = opened.open(archive.file_path(entry["key"]))
            except KeyError:
                raise Refused("archive_incomplete") from None
            with source, scratch.open("wb") as target:
                shutil.copyfileobj(source, target)
            new_key = rekey(entry["key"])
            assert new_key is not None
            blobs.upload_from(scratch, new_key, entry.get("content_type") or DEFAULT_MIME)
            files += 1
        scratch.unlink(missing_ok=True)
        if files != manifest.get("files", {}).get("count"):
            raise Refused("archive_incomplete")
    return {"tables": counts, "files": files}
