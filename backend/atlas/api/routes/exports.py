"""Export and restore (plan v2 sections 7 and 9.13): ask for an export, see how it
stands, fetch its file; and put an export back into a space that holds nothing."""

import datetime
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.api.deps import AuthDep, DbDep, SettingsDep
from atlas.api.errors import ApiError
from atlas.api.routes.items import JobOut
from atlas.api.routes.sources import UploadTarget
from atlas.db.ids import new_id
from atlas.db.models import Export
from atlas.export import restore, work
from atlas.logging import get_logger
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers

router = APIRouter(tags=["exports"])
log = get_logger("atlas.api.exports")

ProvidersDep = Annotated[Providers, Depends(get_providers)]
ExportKind = Literal["full"]
ExportStatus = Literal["queued", "running", "done", "failed"]


class ExportIn(BaseModel):
    # `full`: everything this space holds, in one archive it can be restored from.
    kind: ExportKind


class ExportOut(BaseModel):
    id: uuid.UUID
    kind: ExportKind
    status: ExportStatus
    # A code, set when the export failed.
    error: str | None
    requested_at: datetime.datetime
    finished_at: datetime.datetime | None
    # The size of the file, once written.
    bytes: int | None
    # Whether the file can still be fetched: only the newest of a kind is kept.
    has_file: bool
    # A link to the file that works for a few minutes. Only from GET /exports/{id}.
    download_url: str | None = None


def _out(export: Export, download_url: str | None = None) -> ExportOut:
    return ExportOut(
        id=export.id,
        kind=export.kind,
        status=export.status,
        error=export.error,
        requested_at=export.requested_at,
        finished_at=export.finished_at,
        bytes=export.bytes,
        has_file=export.status == "done" and export.file_key is not None,
        download_url=download_url,
    )


@router.post("/exports", status_code=202)
def request_export(body: ExportIn, db: DbDep, auth: AuthDep) -> ExportOut:
    """Ask for an export. The worker writes it; ask again with GET to see how it stands."""
    if work.in_progress(db, body.kind):
        raise ApiError(409, "export_in_progress", "An export is already being written.")
    export = work.request(db, auth.user_id, body.kind)
    log.info("export.queued", export_id=export.id, kind=export.kind)
    return _out(export)


@router.get("/exports")
def list_exports(db: DbDep) -> list[ExportOut]:
    """Every export ever asked for, newest first."""
    rows = db.scalars(select(Export).order_by(Export.requested_at.desc(), Export.id.desc()))
    return [_out(row) for row in rows]


@router.get("/exports/{export_id}")
def get_export(
    export_id: uuid.UUID, db: DbDep, providers: ProvidersDep, settings: SettingsDep
) -> ExportOut:
    export = db.get(Export, export_id)
    if export is None:
        raise ApiError(404, "export_not_found", "No such export.")
    url = None
    if export.status == "done" and export.file_key is not None:
        url = providers.blobs.signed_download_url(export.file_key, settings.signed_link_ttl_seconds)
    return _out(export, url)


class ImportOut(BaseModel):
    id: uuid.UUID
    # Where the browser sends the export file, straight to object storage.
    upload: UploadTarget


def _must_be_empty(db: Session) -> None:
    if restore.holds(db):
        raise ApiError(
            409,
            "not_empty",
            "This space already holds something. An export is restored into an empty one.",
        )


@router.post("/imports", status_code=201)
def start_import(
    db: DbDep, auth: AuthDep, providers: ProvidersDep, settings: SettingsDep
) -> ImportOut:
    """Begin restoring an export: a link to upload its file to. Only into an empty space."""
    _must_be_empty(db)
    import_id = new_id()
    ttl = settings.signed_link_ttl_seconds
    key = work.upload_key(auth.user_id, import_id)
    log.info("import.started", import_id=import_id)
    return ImportOut(
        id=import_id,
        upload=UploadTarget(
            url=providers.blobs.signed_upload_url(key, work.ARCHIVE_MIME, ttl),
            headers={"Content-Type": work.ARCHIVE_MIME},
            expires_in=ttl,
        ),
    )


@router.post("/imports/{import_id}/complete", status_code=202)
def complete_import(
    import_id: uuid.UUID, db: DbDep, auth: AuthDep, providers: ProvidersDep
) -> JobOut:
    """The file is uploaded: queue the restore. The worker does it, all or nothing;
    ask GET /jobs/{id} how it went."""
    if providers.blobs.head(work.upload_key(auth.user_id, import_id)) is None:
        raise ApiError(409, "upload_missing", "The file has not been uploaded yet.")
    _must_be_empty(db)
    if work.restore_in_progress(db):
        raise ApiError(409, "restore_in_progress", "An export is already being restored.")
    job = work.request_restore(db, auth.user_id, import_id)
    log.info("import.queued", import_id=import_id, job_id=job.id)
    return JobOut(id=job.id, status="queued", error=None)
