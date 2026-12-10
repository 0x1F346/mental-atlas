"""Bringing a file of signals in (M22-T2; plan v2 sections 6B and 9.6).

The owner's browser sends the file straight to object storage; the worker reads it
with the importer the owner chose and writes what it holds. A series holds one value
for one moment, so the same file brought in twice adds nothing the second time.

The file is the owner's and is removed from storage as soon as it has been read, or
has failed to be: what the app keeps is the points and the record of the import.
"""

import datetime
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.ids import new_id
from atlas.db.models import Job, SignalImport
from atlas.db.session import user_session
from atlas.pipeline import queue
from atlas.providers.base import BlobStore
from atlas.signals import series as signals
from atlas.signals.errors import SignalError
from atlas.signals.importers import IMPORTERS, Reading, Unreadable

ACTION = "import_signals"
WAITING, QUEUED, DONE, FAILED = "waiting", "queued", "done", "failed"
MAX_FILE_BYTES = 2_000_000_000
# What a browser may call the two kinds of file.
FILE_TYPES: dict[str, frozenset[str]] = {
    "apple_health": frozenset(
        {"application/zip", "application/x-zip-compressed", "text/xml", "application/xml"}
    ),
    "csv": frozenset({"text/csv", "application/vnd.ms-excel", "text/plain"}),
}


def file_key(user_id: uuid.UUID, import_id: uuid.UUID) -> str:
    return f"signal-imports/{user_id}/{import_id}/file"


def get(session: Session, import_id: uuid.UUID) -> SignalImport:
    row = session.get(SignalImport, import_id)
    if row is None:
        raise SignalError("import_not_found", "No such import.", status=404)
    return row


def start(
    session: Session, user_id: uuid.UUID, *, importer: str, content_type: str
) -> tuple[SignalImport, str]:
    """The record of an import that waits for its file. Returns it with the cleaned
    content type the file is to be sent as."""
    if importer not in IMPORTERS:
        raise SignalError("importer_unknown", "No such kind of file.")
    mime = content_type.split(";")[0].strip().lower()
    if mime not in FILE_TYPES[importer]:
        raise SignalError("unsupported_media_type", "That is not a file of this kind.", status=415)
    import_id = new_id()
    row = SignalImport(
        id=import_id, user_id=user_id, importer=importer, file_key=file_key(user_id, import_id)
    )
    session.add(row)
    session.flush()
    return row, mime


def complete(
    session: Session, row: SignalImport, blobs: BlobStore, series_name: str | None = None
) -> SignalImport:
    """The file has arrived: queue the reading."""
    if row.status != WAITING or row.file_key is None:
        raise SignalError("import_already_sent", "This import is already under way.", status=409)
    info = blobs.head(row.file_key)
    if info is None:
        raise SignalError("file_missing", "The file has not arrived.", status=409)
    if info.bytes > MAX_FILE_BYTES:
        blobs.delete(row.file_key)
        row.status, row.error, row.file_key = FAILED, "file_too_large", None
        session.flush()
        raise SignalError("file_too_large", "That file is too large.", status=413)
    payload: dict[str, Any] = {"action": ACTION, "import_id": str(row.id)}
    name = " ".join((series_name or "").split())[: signals.MAX_NAME_CHARS]
    if name:
        # The owner's own word for a series: kept on the job only until it has run.
        payload["series_name"] = name
    row.status = QUEUED
    queue.enqueue_item(session, row.user_id, payload)
    session.flush()
    return row


def listing(session: Session, limit: int = 20) -> list[SignalImport]:
    return list(
        session.scalars(
            select(SignalImport)
            .order_by(SignalImport.created_at.desc(), SignalImport.id.desc())
            .limit(limit)
        )
    )


def run(user_id: uuid.UUID, payload: dict[str, Any], blobs: BlobStore, workdir: Path) -> None:
    """Read one uploaded file and write its points. Raises `Unreadable` for a file the
    importer cannot read."""
    import_id = uuid.UUID(str(payload["import_id"]))
    with user_session(user_id) as session:
        row = get(session, import_id)
        if row.status != QUEUED or row.file_key is None:
            return
        importer, key = IMPORTERS[row.importer], row.file_key
    path = workdir / "upload"
    blobs.download_to(key, path)

    # Gathered by series before anything is written: a file that turns out unreadable
    # half way writes nothing.
    by_series: dict[tuple[str | None, str], list[Reading]] = {}
    read = 0
    first: datetime.datetime | None = None
    last: datetime.datetime | None = None
    for reading in importer.read(path, payload.get("series_name")):
        by_series.setdefault((reading.key, reading.name.lower()), []).append(reading)
        read += 1
        first = reading.at if first is None or reading.at < first else first
        last = reading.at if last is None or reading.at > last else last
    if read == 0:
        raise Unreadable("nothing_to_import")

    with user_session(user_id) as session:
        row = get(session, import_id)
        added = 0
        for (fixed, _), readings in by_series.items():
            one = readings[0]
            if fixed is not None:
                series = signals.ensure(
                    session, user_id, key=fixed, name=one.name, unit=one.unit, importer=row.importer
                )
            else:
                # The owner's own name for it: the series of that name, or a new one.
                series = signals.by_name(session, one.name) or signals.ensure(
                    session,
                    user_id,
                    key=signals.own_key(),
                    name=one.name,
                    unit=one.unit,
                    importer=row.importer,
                )
            added += signals.write_imported(
                session, series, ((reading.at, reading.value) for reading in readings), row.id
            )
        row.status, row.error = DONE, None
        row.points_read, row.points_added = read, added
        row.range_from, row.range_to = first, last
        row.finished_at = func.now()
        row.file_key = None
    blobs.delete(key)


def failed(session: Session, payload: dict[str, Any], code: str, blobs: BlobStore) -> None:
    """Record that an import could not be read, and remove its file."""
    row = session.get(SignalImport, uuid.UUID(str(payload["import_id"])))
    if row is None:
        return
    if row.file_key is not None:
        blobs.delete(row.file_key)
    row.status, row.error, row.file_key = FAILED, code, None
    row.finished_at = func.now()
    session.flush()


def pending(session: Session) -> bool:
    """Whether an import is waiting for the worker or being read."""
    return (
        session.scalar(
            select(Job.id)
            .where(Job.payload["action"].astext == ACTION, Job.status.in_(["queued", "running"]))
            .limit(1)
        )
        is not None
    )
