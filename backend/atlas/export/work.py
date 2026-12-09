"""The export work the worker does. Queued by the API, run as item jobs."""

import datetime
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import Export, Job
from atlas.db.session import get_engine, set_current_user, user_session
from atlas.export import archive, erase, profiles, restore
from atlas.export.errors import Refused
from atlas.pipeline import queue
from atlas.providers.base import BlobStore

# The item jobs: one writes an export, one restores an uploaded export into an empty
# space, one deletes everything.
EXPORT = "export"
RESTORE = "restore_archive"
ERASE = "erase_everything"
ACTIONS = frozenset({EXPORT, RESTORE, ERASE})
ARCHIVE_MIME = "application/zip"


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


def request(
    session: Session,
    user_id: uuid.UUID,
    kind: str,
    profile: str | None = None,
    options: dict[str, Any] | None = None,
) -> Export:
    """Log an export and queue the job that writes it."""
    export = Export(user_id=user_id, kind=kind, profile=profile, options=options or {})
    session.add(export)
    session.flush()
    queue.enqueue_item(session, user_id, {"action": EXPORT, "export_id": str(export.id)})
    return export


def in_progress(session: Session, kind: str, profile: str | None = None) -> bool:
    return (
        session.scalar(
            select(Export.id)
            .where(
                Export.kind == kind,
                Export.profile.is_not_distinct_from(profile),
                Export.status.in_(["queued", "running"]),
            )
            .limit(1)
        )
        is not None
    )


def upload_key(user_id: uuid.UUID, import_id: uuid.UUID) -> str:
    """Where an export uploaded to be restored waits for the worker."""
    return f"imports/{user_id}/{import_id}.zip"


def request_restore(session: Session, user_id: uuid.UUID, import_id: uuid.UUID) -> Job:
    return queue.enqueue_item(session, user_id, {"action": RESTORE, "import_id": str(import_id)})


def request_erase(session: Session, user_id: uuid.UUID) -> Job:
    return queue.enqueue_item(session, user_id, {"action": ERASE})


def _waiting(session: Session, *actions: str) -> bool:
    return (
        session.scalar(
            select(Job.id)
            .where(
                Job.stage == queue.ITEM_STAGE,
                Job.payload["action"].astext.in_(actions),
                Job.status.in_(["queued", "running"]),
            )
            .limit(1)
        )
        is not None
    )


def restore_in_progress(session: Session) -> bool:
    """A restore is waiting or running; or everything is about to be deleted, which
    would take a restore with it."""
    return _waiting(session, RESTORE, ERASE)


def erase_in_progress(session: Session) -> bool:
    return _waiting(session, ERASE)


def run(
    user_id: uuid.UUID,
    job_id: uuid.UUID,
    payload: dict[str, Any],
    blobs: BlobStore,
    workdir: Path,
) -> dict[str, Any]:
    """Do one job of this package. Returns counts to keep on the job."""
    if payload.get("action") == RESTORE:
        return _restore(user_id, payload, blobs, workdir)
    if payload.get("action") == ERASE:
        with user_session(user_id) as session:
            return {"erased": erase.erase(session, user_id, blobs, job_id)}
    _export(user_id, payload, blobs, workdir)
    return {}


def _restore(
    user_id: uuid.UUID, payload: dict[str, Any], blobs: BlobStore, workdir: Path
) -> dict[str, Any]:
    """Fill the user's empty space from the export they uploaded, all or nothing."""
    key = upload_key(user_id, uuid.UUID(payload["import_id"]))
    if blobs.head(key) is None:
        raise Refused("upload_missing")
    path = workdir / "upload.zip"
    blobs.download_to(key, path)
    with user_session(user_id) as session:
        counts = restore.restore(session, user_id, path, blobs, workdir)
    # The uploaded copy has done its work: what it held is in the space now.
    blobs.delete(key)
    return {"restored": counts}


def _export(user_id: uuid.UUID, payload: dict[str, Any], blobs: BlobStore, workdir: Path) -> None:
    """Write one export. Running it again writes the same file again."""
    export_id = uuid.UUID(payload["export_id"])
    with user_session(user_id) as session:
        export = session.get(Export, export_id)
        if export is None:
            raise Refused("export_not_found")
        export.status = "running"
        export.error = None

    path = workdir / "archive.zip"
    if export.profile is not None:
        if export.profile not in profiles.PROFILES:
            raise Refused("unknown_profile")
        # A curated export reads the atlas as every reader does: live rows only.
        with user_session(user_id) as session:
            counts = profiles.write(session, export.profile, export.options, path)
    else:
        with snapshot_session(user_id) as session:
            counts = archive.write_full(session, user_id, blobs, path, workdir).counts()
    key = file_key(user_id, export, datetime.datetime.now(datetime.UTC).date())
    blobs.upload_from(path, key, ARCHIVE_MIME)

    with user_session(user_id) as session:
        export = session.get(Export, export_id)
        if export is None:
            # Everything was deleted while this was being written.
            blobs.delete(key)
            raise Refused("export_not_found")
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
        export.counts = counts
        export.finished_at = func.now()
    for old in replaced:
        blobs.delete(old)


def failed(
    session: Session, user_id: uuid.UUID, payload: dict[str, Any], code: str, blobs: BlobStore
) -> None:
    """Record that a job of this package gave up."""
    if payload.get("action") == RESTORE:
        # Nothing was restored, and the uploaded copy is not kept waiting.
        blobs.delete(upload_key(user_id, uuid.UUID(payload["import_id"])))
        return
    if payload.get("action") == ERASE:
        return
    export = session.get(Export, uuid.UUID(payload["export_id"]))
    if export is not None:
        export.status = "failed"
        export.error = code
        export.finished_at = func.now()
