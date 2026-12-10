"""Body signals (plan v2 sections 7 and 9.6): series, their points, and manual entry.

A series is charted only when the owner has switched it on. A point is the owner's
own entry or something an importer read from the owner's own file. No model is
involved in any route here, and nothing reads a value for meaning.
"""

import datetime
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.db.models import SignalImport, SignalPoint
from atlas.logging import get_logger
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers
from atlas.settings import get_settings
from atlas.signals import imports
from atlas.signals import series as signals
from atlas.signals.errors import SignalError

router = APIRouter(tags=["signals"])
log = get_logger("atlas.api.signals")
ProvidersDep = Annotated[Providers, Depends(get_providers)]

Origin = Literal["manual", "import"]
Value = Annotated[float, Field(allow_inf_nan=False)]
# A fixed word for a known measure, or `custom_` and an id: never the owner's own words.
Key = Annotated[str, Path(pattern=signals.KEY_PATTERN)]


def refused(error: SignalError) -> ApiError:
    return ApiError(error.status, error.code, error.message)


class SeriesCreate(BaseModel):
    name: str
    unit: str = ""


class SeriesEdit(BaseModel):
    name: str | None = None
    unit: str | None = None
    # The owner's switch: only a series that is on is charted.
    visible: bool | None = None

    @model_validator(mode="after")
    def something(self) -> "SeriesEdit":
        if self.name is None and self.unit is None and self.visible is None:
            raise ValueError("give something to change")
        return self


class SeriesOut(BaseModel):
    key: str
    name: str
    unit: str
    origin: Origin
    # Which importer first brought it in, for a series that came from a file.
    importer: str | None
    visible: bool
    # How many values it holds and over what time. Facts about the data, not about
    # how often anything was entered.
    points: int
    first_at: datetime.datetime | None
    last_at: datetime.datetime | None


class SeriesList(BaseModel):
    # By name.
    series: list[SeriesOut]


class PointIn(BaseModel):
    # With its time zone.
    at: AwareDatetime
    value: Value


class PointOut(BaseModel):
    id: uuid.UUID
    at: datetime.datetime
    value: float
    # True for a value read from a file, false for one entered by hand.
    imported: bool


class SeriesDetail(SeriesOut):
    # Oldest first.
    values: list[PointOut]


def series_out(found: signals.Listed) -> SeriesOut:
    row = found.series
    return SeriesOut(
        key=row.key,
        name=row.name,
        unit=row.unit,
        origin="import" if row.origin == signals.IMPORT else "manual",
        importer=row.importer,
        visible=row.visible,
        points=found.points,
        first_at=found.first_at,
        last_at=found.last_at,
    )


def _point_out(row: SignalPoint) -> PointOut:
    return PointOut(id=row.id, at=row.at, value=row.value, imported=row.import_id is not None)


def _one(db: DbDep, key: str) -> signals.Listed:
    for found in signals.listing(db):
        if found.series.key == key:
            return found
    raise ApiError(404, "series_not_found", "No such series.")


@router.get("/signals")
def list_signals(db: DbDep) -> SeriesList:
    return SeriesList(series=[series_out(found) for found in signals.listing(db)])


@router.post("/signals", status_code=201)
def create_signal(body: SeriesCreate, auth: AuthDep, db: DbDep) -> SeriesOut:
    """A series of the owner's own, to enter by hand."""
    try:
        row = signals.create(db, auth.user_id, name=body.name, unit=body.unit)
    except SignalError as error:
        raise refused(error) from error
    log.info("signals.series_created", series_id=str(row.id))
    return series_out(_one(db, row.key))


@router.get("/signals/{key}")
def get_signal(
    key: Key,
    db: DbDep,
    since: AwareDatetime | None = None,
    until: AwareDatetime | None = None,
    limit: Annotated[int, Query(ge=1, le=signals.MAX_POINTS_READ)] = signals.MAX_POINTS_READ,
) -> SeriesDetail:
    try:
        row = signals.get(db, key)
    except SignalError as error:
        raise refused(error) from error
    values = signals.points(db, row, since=since, until=until, limit=limit)
    return SeriesDetail(
        **series_out(_one(db, row.key)).model_dump(),
        values=[_point_out(point) for point in values],
    )


@router.patch("/signals/{key}")
def edit_signal(key: Key, body: SeriesEdit, db: DbDep) -> SeriesOut:
    try:
        row = signals.change(
            db, signals.get(db, key), name=body.name, unit=body.unit, visible=body.visible
        )
    except SignalError as error:
        raise refused(error) from error
    return series_out(_one(db, row.key))


@router.delete("/signals/{key}", status_code=204)
def delete_signal(key: Key, db: DbDep) -> None:
    """Remove a series and every value of it."""
    try:
        signals.remove(db, signals.get(db, key))
    except SignalError as error:
        raise refused(error) from error
    log.info("signals.series_removed")


@router.post("/signals/{key}/points", status_code=201)
def add_point(key: Key, body: PointIn, db: DbDep) -> PointOut:
    """Enter one value by hand. A value for a moment that has one replaces it."""
    try:
        point = signals.add_point(db, signals.get(db, key), at=body.at, value=body.value)
    except SignalError as error:
        raise refused(error) from error
    return _point_out(point)


@router.delete("/signals/{key}/points/{point_id}", status_code=204)
def delete_point(key: Key, point_id: uuid.UUID, db: DbDep) -> None:
    try:
        signals.remove_point(db, signals.get(db, key), point_id)
    except SignalError as error:
        raise refused(error) from error


# --- Bringing a file in (M22-T2) ---

Importer = Literal["apple_health", "csv"]
ImportStatus = Literal["waiting", "queued", "done", "failed"]


class SignalImportCreate(BaseModel):
    importer: Importer
    content_type: str = Field(max_length=100)


class SignalImportOut(BaseModel):
    id: uuid.UUID
    importer: Importer
    status: ImportStatus
    # A fixed code for why a file could not be read; never anything from the file.
    error: str | None
    range_from: datetime.datetime | None
    range_to: datetime.datetime | None
    points_read: int
    points_added: int
    created_at: datetime.datetime
    finished_at: datetime.datetime | None


class SignalImportUpload(BaseModel):
    url: str
    method: str = "PUT"
    headers: dict[str, str]
    expires_in: int


class SignalImportCreated(SignalImportOut):
    upload: SignalImportUpload


class SignalImportComplete(BaseModel):
    # For a CSV file with no column naming its series: the owner's name for it.
    series_name: str | None = Field(default=None, max_length=signals.MAX_NAME_CHARS)


def _import_out(row: SignalImport) -> SignalImportOut:
    return SignalImportOut(
        id=row.id,
        importer=row.importer,
        status=row.status,
        error=row.error,
        range_from=row.range_from,
        range_to=row.range_to,
        points_read=row.points_read,
        points_added=row.points_added,
        created_at=row.created_at,
        finished_at=row.finished_at,
    )


class SignalImportList(BaseModel):
    # Newest first.
    imports: list[SignalImportOut]


@router.get("/signal-imports", response_model=SignalImportList)
def list_imports(db: DbDep) -> SignalImportList:
    return SignalImportList(imports=[_import_out(row) for row in imports.listing(db)])


@router.post("/signal-imports", response_model=SignalImportCreated, status_code=201)
def create_import(
    body: SignalImportCreate, db: DbDep, auth: AuthDep, providers: ProvidersDep
) -> SignalImportCreated:
    """The record of an import and a link the browser sends the file to."""
    try:
        row, mime = imports.start(
            db, auth.user_id, importer=body.importer, content_type=body.content_type
        )
    except SignalError as error:
        raise refused(error) from error
    db.refresh(row)
    ttl = get_settings().signed_link_ttl_seconds
    assert row.file_key is not None
    upload = SignalImportUpload(
        url=providers.blobs.signed_upload_url(row.file_key, mime, ttl),
        headers={"Content-Type": mime},
        expires_in=ttl,
    )
    log.info("signals.import_created", import_id=str(row.id), importer=row.importer)
    return SignalImportCreated(**_import_out(row).model_dump(), upload=upload)


@router.post(
    "/signal-imports/{import_id}/complete", response_model=SignalImportOut, status_code=202
)
def complete_import(
    import_id: uuid.UUID, body: SignalImportComplete, db: DbDep, providers: ProvidersDep
) -> SignalImportOut:
    """The file has arrived: hand it to the worker."""
    try:
        row = imports.complete(db, imports.get(db, import_id), providers.blobs, body.series_name)
    except SignalError as error:
        if error.code == "file_too_large":
            db.commit()  # the refusal is recorded on the import
        raise refused(error) from error
    db.refresh(row)
    log.info("signals.import_queued", import_id=str(row.id))
    return _import_out(row)
