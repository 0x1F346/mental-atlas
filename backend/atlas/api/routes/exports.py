"""Export and restore (plan v2 sections 7 and 9.13): ask for an export, see how it
stands, fetch its file; and put an export back into a space that holds nothing."""

import datetime
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.api.deps import AuthDep, DbDep, SettingsDep
from atlas.api.errors import ApiError
from atlas.api.routes.auth import login_limiter
from atlas.api.routes.items import JobOut
from atlas.api.routes.sources import UploadTarget
from atlas.api.security import verify_password
from atlas.db.ids import new_id
from atlas.db.models import Export, User
from atlas.export import profiles, restore, work
from atlas.logging import get_logger
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers

router = APIRouter(tags=["exports"])
log = get_logger("atlas.api.exports")

ProvidersDep = Annotated[Providers, Depends(get_providers)]
ExportKind = Literal["full", "curated"]
ExportStatus = Literal["queued", "running", "done", "failed"]


class ExportIn(BaseModel):
    # `full`: everything this space holds, in one archive it can be restored from.
    # `curated`: one named profile of the atlas, made to be shared.
    kind: ExportKind
    # The profile of a curated export. See GET /export-profiles.
    profile: str | None = None
    # A curated export holds no quotes and no other people unless these say so.
    include_quotes: bool = False
    include_people: bool = False

    @model_validator(mode="after")
    def fits(self) -> "ExportIn":
        if (self.kind == "curated") != (self.profile is not None):
            raise ValueError("a curated export names a profile, and a full one does not")
        if self.kind == "full" and (self.include_quotes or self.include_people):
            raise ValueError("a full export holds everything; it takes no choices")
        return self


class ProfileOut(BaseModel):
    key: str
    name: str
    about: str


class ExportOut(BaseModel):
    id: uuid.UUID
    kind: ExportKind
    # Of a curated export: its profile, by key and by name, and the choices made.
    profile: str | None
    profile_name: str | None
    include_quotes: bool
    include_people: bool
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
    known = profiles.PROFILES.get(export.profile or "")
    options = profiles.Options.of(export.options)
    return ExportOut(
        id=export.id,
        kind=export.kind,
        profile=export.profile,
        profile_name=known.name if known else export.profile,
        include_quotes=options.include_quotes,
        include_people=options.include_people,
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
    if body.profile is not None and body.profile not in profiles.PROFILES:
        raise ApiError(422, "unknown_profile", "There is no such profile.")
    if work.in_progress(db, body.kind, body.profile):
        raise ApiError(409, "export_in_progress", "This export is already being written.")
    options = (
        {"include_quotes": body.include_quotes, "include_people": body.include_people}
        if body.kind == "curated"
        else {}
    )
    export = work.request(db, auth.user_id, body.kind, body.profile, options)
    log.info("export.queued", export_id=export.id, kind=export.kind, profile=export.profile)
    return _out(export)


@router.get("/export-profiles")
def list_profiles() -> list[ProfileOut]:
    """The curated profiles: named parts of the atlas that can be exported to share."""
    return [
        ProfileOut(key=profile.key, name=profile.name, about=profile.about)
        for profile in profiles.PROFILES.values()
    ]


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


class DeleteEverythingIn(BaseModel):
    # The owner's password, asked for again: a signed-in browser left open is not enough.
    password: str = Field(min_length=1)


@router.post("/delete-everything", status_code=202)
def delete_everything(
    body: DeleteEverythingIn, request: Request, db: DbDep, auth: AuthDep
) -> JobOut:
    """Delete everything this space holds, for good: every row and every file. The
    account stays, signed in to an empty space. It cannot be undone, and it does not
    reach copies outside the space. The worker does it; ask GET /jobs/{id} how it went."""
    client = request.client.host if request.client else "unknown"
    if login_limiter.blocked(client):
        raise ApiError(429, "too_many_attempts", "Too many attempts. Wait a minute.")
    login_limiter.record_attempt(client)
    user = db.get(User, auth.user_id)
    if user is None or not verify_password(user.password_hash, body.password):
        log.warning("erase.wrong_password")
        raise ApiError(403, "wrong_password", "That is not your password. Nothing was deleted.")
    login_limiter.forgive(client)
    if work.erase_in_progress(db):
        raise ApiError(409, "erase_in_progress", "Everything is already being deleted.")
    job = work.request_erase(db, auth.user_id)
    log.info("erase.queued", job_id=job.id)
    return JobOut(id=job.id, status="queued", error=None)
