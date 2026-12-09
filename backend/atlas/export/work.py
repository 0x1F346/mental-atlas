"""The export work the worker does. Queued by the API, run as item jobs."""

import datetime
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import Export
from atlas.db.session import get_engine, set_current_user, user_session
from atlas.export import archive
from atlas.pipeline import queue
from atlas.providers.base import BlobStore

# The item job that writes an export.
EXPORT = "export"
ACTIONS = frozenset({EXPORT})
ARCHIVE_MIME = "application/zip"


class ExportRefused(Exception):
    """Work that cannot be done, however often it is tried. Carries a code, never content."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@contextmanager
def snapshot_session(user_id: uuid.UUID) -> Iterator[Session]:
    """One transaction scoped to `user_id` that sees the database as it was when it
    began, so a long read of every table gives tables that agree with each other."""
    with Session(get_engine(), expire_on_commit=False) as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        set_current_user(session, user_id)
        yield session
        session.commit()


def file_key(user_id: uuid.UUID, export: Export, day: datetime.date) -> str:
    name = "mental-atlas" if export.profile is None else f"mental-atlas-{export.profile}"
    return f"exports/{user_id}/{export.id}/{name}-{day.isoformat()}.zip"


def request(session: Session, user_id: uuid.UUID, kind: str) -> Export:
    """Log an export and queue the job that writes it."""
    export = Export(user_id=user_id, kind=kind)
    session.add(export)
    session.flush()
    queue.enqueue_item(session, user_id, {"action": EXPORT, "export_id": str(export.id)})
    return export


def in_progress(session: Session, kind: str) -> bool:
    return (
        session.scalar(
            select(Export.id)
            .where(Export.kind == kind, Export.status.in_(["queued", "running"]))
            .limit(1)
        )
        is not None
    )


def run(user_id: uuid.UUID, payload: dict[str, Any], blobs: BlobStore, workdir: Path) -> None:
    """Do one export job. Running it again writes the same file again."""
    export_id = uuid.UUID(payload["export_id"])
    with user_session(user_id) as session:
        export = session.get(Export, export_id)
        if export is None:
            raise ExportRefused("export_not_found")
        export.status = "running"
        export.error = None

    path = workdir / "archive.zip"
    with snapshot_session(user_id) as session:
        written = archive.write_full(session, user_id, blobs, path, workdir)
    key = file_key(user_id, export, datetime.datetime.now(datetime.UTC).date())
    blobs.upload_from(path, key, ARCHIVE_MIME)

    with user_session(user_id) as session:
        export = session.get(Export, export_id)
        if export is None:
            # Everything was deleted while this was being written.
            blobs.delete(key)
            raise ExportRefused("export_not_found")
        # The newest archive of a kind is the one kept: an earlier one is a second full
        # copy of everything, and nothing needs two.
        earlier = session.scalars(
            select(Export).where(
                Export.id != export.id,
                Export.kind == export.kind,
                Export.profile.is_not_distinct_from(export.profile),
                Export.file_key.is_not(None),
            )
        ).all()
        replaced = [row.file_key for row in earlier if row.file_key and row.file_key != key]
        for row in earlier:
            row.file_key = None
        export.status = "done"
        export.file_key = key
        export.bytes = path.stat().st_size
        export.counts = written.counts()
        export.finished_at = func.now()
    for old in replaced:
        blobs.delete(old)


def failed(session: Session, payload: dict[str, Any], code: str) -> None:
    """Record that an export job gave up."""
    export = session.get(Export, uuid.UUID(payload["export_id"]))
    if export is not None:
        export.status = "failed"
        export.error = code
        export.finished_at = func.now()
