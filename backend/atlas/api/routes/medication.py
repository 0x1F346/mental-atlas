"""Medication and supplements (plan v2 sections 7 and 9.6).

Substances, regimens, what the owner logged for a dose, and lab results. All of it
is the owner's own record, written by the API as given. No model is involved in any
route here, nothing here writes the atlas, and nothing reads a dose: it is text.
"""

import datetime
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field, model_validator
from sqlalchemy import select

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.db.models import IntakeEvent, LabResult, Regimen, Substance
from atlas.logging import get_logger
from atlas.medication import export as history
from atlas.medication import intake, labs, regimens, told
from atlas.medication.errors import MedicationError
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers
from atlas.settings import get_settings

router = APIRouter(tags=["medication"])
log = get_logger("atlas.api.medication")

ProvidersDep = Annotated[Providers, Depends(get_providers)]

SubstanceKind = Literal["medication", "supplement", "hormone", "other"]
Outcome = Literal["taken", "skipped", "late"]
ClockTime = Annotated[str, Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")]
Weekday = Annotated[int, Field(ge=0, le=6)]


def _refused(error: MedicationError) -> ApiError:
    return ApiError(error.status, error.code, error.message)


# --- Substances ---------------------------------------------------------------


class SubstanceCreate(BaseModel):
    name: str
    kind: SubstanceKind = "medication"
    # Tablet, drops, patch: the owner's own word.
    form: str = ""
    notes: str = ""


class SubstanceEdit(BaseModel):
    name: str | None = None
    kind: SubstanceKind | None = None
    form: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def something(self) -> "SubstanceEdit":
        if not self.model_fields_set:
            raise ValueError("give something to change")
        return self


class SubstanceOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: SubstanceKind
    form: str
    notes: str


class SubstanceList(BaseModel):
    # By name.
    substances: list[SubstanceOut]


def _substance_out(row: Substance) -> SubstanceOut:
    return SubstanceOut(id=row.id, name=row.name, kind=row.kind, form=row.form, notes=row.notes)


@router.get("/substances")
def list_substances(db: DbDep) -> SubstanceList:
    return SubstanceList(substances=[_substance_out(row) for row in regimens.substances(db)])


@router.post("/substances", status_code=201)
def create_substance(body: SubstanceCreate, auth: AuthDep, db: DbDep) -> SubstanceOut:
    try:
        row = regimens.create_substance(
            db, auth.user_id, name=body.name, kind=body.kind, form=body.form, notes=body.notes
        )
    except MedicationError as error:
        raise _refused(error) from error
    log.info("medication.substance_created", substance_id=str(row.id), kind=row.kind)
    return _substance_out(row)


@router.patch("/substances/{substance_id}")
def edit_substance(substance_id: uuid.UUID, body: SubstanceEdit, db: DbDep) -> SubstanceOut:
    try:
        row = regimens.change_substance(
            db,
            regimens.get_substance(db, substance_id),
            name=body.name,
            kind=body.kind,
            form=body.form,
            notes=body.notes,
        )
    except MedicationError as error:
        raise _refused(error) from error
    return _substance_out(row)


@router.delete("/substances/{substance_id}", status_code=204)
def delete_substance(substance_id: uuid.UUID, db: DbDep) -> None:
    """Remove an entry made by mistake, with its regimens and what was logged."""
    try:
        regimens.remove_substance(db, regimens.get_substance(db, substance_id))
    except MedicationError as error:
        raise _refused(error) from error
    log.info("medication.substance_removed", substance_id=str(substance_id))


# --- Regimens -----------------------------------------------------------------


class Schedule(BaseModel):
    """When a regimen asks for a dose. Times are the owner's own clock times."""

    kind: Literal["daily", "weekly", "as_needed"]
    times: list[ClockTime] = Field(default_factory=list, max_length=regimens.MAX_TIMES)
    # For weekly: 0 is Monday, 6 is Sunday.
    weekdays: list[Weekday] = Field(default_factory=list)


class RegimenCreate(BaseModel):
    substance_id: uuid.UUID
    # Exactly as the owner types it. Never parsed, converted or compared.
    dose_text: str
    schedule: Schedule
    started_on: datetime.date
    ended_on: datetime.date | None = None
    reason_text: str = ""
    prescriber: str = ""
    # An earlier regimen of the same substance that this one takes the place of: it
    # ends the day before this one starts, and stays in the history.
    replaces: uuid.UUID | None = None


class RegimenEdit(BaseModel):
    """A correction to a regimen, or its end. `ended_on: null` lets it run again."""

    dose_text: str | None = None
    schedule: Schedule | None = None
    started_on: datetime.date | None = None
    ended_on: datetime.date | None = None
    reason_text: str | None = None
    prescriber: str | None = None

    @model_validator(mode="after")
    def something(self) -> "RegimenEdit":
        if not self.model_fields_set:
            raise ValueError("give something to change")
        return self


class RegimenOut(BaseModel):
    id: uuid.UUID
    substance_id: uuid.UUID
    substance_name: str
    substance_kind: SubstanceKind
    dose_text: str
    schedule: Schedule
    started_on: datetime.date
    ended_on: datetime.date | None
    reason_text: str
    prescriber: str


class RegimenList(BaseModel):
    # The ones still running first, then by when they started, latest first.
    regimens: list[RegimenOut]


def _regimens_out(db: DbDep, rows: list[Regimen]) -> list[RegimenOut]:
    wanted = {row.substance_id for row in rows}
    named = (
        {s.id: s for s in db.scalars(select(Substance).where(Substance.id.in_(wanted)))}
        if wanted
        else {}
    )
    return [
        RegimenOut(
            id=row.id,
            substance_id=row.substance_id,
            substance_name=named[row.substance_id].name,
            substance_kind=named[row.substance_id].kind,
            dose_text=row.dose_text,
            schedule=Schedule(**row.schedule),
            started_on=row.started_on,
            ended_on=row.ended_on,
            reason_text=row.reason_text,
            prescriber=row.prescriber,
        )
        for row in rows
    ]


@router.get("/regimens")
def list_regimens(db: DbDep) -> RegimenList:
    return RegimenList(regimens=_regimens_out(db, regimens.listing(db)))


@router.post("/regimens", status_code=201)
def create_regimen(body: RegimenCreate, auth: AuthDep, db: DbDep) -> RegimenOut:
    try:
        row = regimens.create(
            db,
            auth.user_id,
            substance_id=body.substance_id,
            dose_text=body.dose_text,
            schedule=body.schedule.model_dump(),
            started_on=body.started_on,
            ended_on=body.ended_on,
            reason_text=body.reason_text,
            prescriber=body.prescriber,
            replaces=body.replaces,
        )
    except MedicationError as error:
        raise _refused(error) from error
    log.info("medication.regimen_created", regimen_id=str(row.id), replaces=body.replaces)
    return _regimens_out(db, [row])[0]


@router.patch("/regimens/{regimen_id}")
def edit_regimen(regimen_id: uuid.UUID, body: RegimenEdit, db: DbDep) -> RegimenOut:
    try:
        row = regimens.change(
            db,
            regimens.get(db, regimen_id),
            dose_text=body.dose_text,
            schedule=body.schedule.model_dump() if body.schedule is not None else None,
            started_on=body.started_on,
            ended_on=body.ended_on,
            clear_end="ended_on" in body.model_fields_set and body.ended_on is None,
            reason_text=body.reason_text,
            prescriber=body.prescriber,
        )
    except MedicationError as error:
        raise _refused(error) from error
    return _regimens_out(db, [row])[0]


@router.delete("/regimens/{regimen_id}", status_code=204)
def delete_regimen(regimen_id: uuid.UUID, db: DbDep) -> None:
    """Remove a regimen entered by mistake, with what was logged for it. To keep the
    history, end it instead."""
    try:
        regimens.remove(db, regimens.get(db, regimen_id))
    except MedicationError as error:
        raise _refused(error) from error
    log.info("medication.regimen_removed", regimen_id=str(regimen_id))


# --- Intake -------------------------------------------------------------------


class IntakeCreate(BaseModel):
    regimen_id: uuid.UUID
    outcome: Outcome
    # The scheduled time this answers, with its zone. Left out for a dose as needed.
    due_at: AwareDatetime | None = None
    # When it was; left out, it is now.
    at: AwareDatetime | None = None
    note: str = ""


class IntakeOut(BaseModel):
    id: uuid.UUID
    regimen_id: uuid.UUID
    due_at: datetime.datetime | None
    at: datetime.datetime
    outcome: Outcome
    note: str


class SlotOut(BaseModel):
    """One scheduled dose of the day. `intake` is what the owner logged for it; a
    dose with nothing logged has none, and nothing more is said of it."""

    regimen_id: uuid.UUID
    substance_name: str
    dose_text: str
    time: str
    due_at: datetime.datetime
    intake: IntakeOut | None


class AsNeededOut(BaseModel):
    regimen_id: uuid.UUID
    substance_name: str
    dose_text: str
    intakes: list[IntakeOut]


class TodayOut(BaseModel):
    day: datetime.date
    # In order of time.
    slots: list[SlotOut]
    as_needed: list[AsNeededOut]


def _intake_out(row: IntakeEvent) -> IntakeOut:
    return IntakeOut(
        id=row.id,
        regimen_id=row.regimen_id,
        due_at=row.due_at,
        at=row.at,
        outcome=row.outcome,
        note=row.note,
    )


def utc_midnight() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC).replace(hour=0, minute=0, second=0, microsecond=0)


@router.get("/intake/today")
def get_today(
    db: DbDep, day_start: AwareDatetime | None = None, day: datetime.date | None = None
) -> TodayOut:
    """What is due on one day; any day can be asked for. `day_start` is the owner's own
    midnight and `day` its date on their calendar. Without `day` the date is read from
    `day_start` in the zone it was given with; without either, today in UTC."""
    try:
        found = intake.for_day(db, day_start or utc_midnight(), day)
    except MedicationError as error:
        raise _refused(error) from error
    return TodayOut(
        day=found.day,
        slots=[
            SlotOut(
                regimen_id=slot.regimen.id,
                substance_name=slot.substance.name,
                dose_text=slot.regimen.dose_text,
                time=slot.time,
                due_at=slot.due_at,
                intake=_intake_out(slot.intake) if slot.intake is not None else None,
            )
            for slot in found.slots
        ],
        as_needed=[
            AsNeededOut(
                regimen_id=entry.regimen.id,
                substance_name=entry.substance.name,
                dose_text=entry.regimen.dose_text,
                intakes=[_intake_out(row) for row in entry.intakes],
            )
            for entry in found.as_needed
        ],
    )


@router.post("/intake", status_code=201)
def log_intake(body: IntakeCreate, auth: AuthDep, db: DbDep) -> IntakeOut:
    """Log one dose. Logging a scheduled dose again changes what was logged for it."""
    try:
        row = intake.log(
            db,
            auth.user_id,
            regimen_id=body.regimen_id,
            outcome=body.outcome,
            due_at=body.due_at,
            at=body.at,
            note=body.note,
        )
    except MedicationError as error:
        raise _refused(error) from error
    log.info("medication.intake_logged", intake_id=str(row.id), outcome=row.outcome)
    return _intake_out(row)


@router.delete("/intake/{intake_id}", status_code=204)
def delete_intake(intake_id: uuid.UUID, db: DbDep) -> None:
    """Take back a tap."""
    try:
        intake.remove(db, intake.get(db, intake_id))
    except MedicationError as error:
        raise _refused(error) from error


class ToldIn(BaseModel):
    # What the owner just wrote to Ljós. Read here and kept nowhere.
    text: str = Field(max_length=20000)


class DoseOffer(BaseModel):
    """A dose the owner said they took or skipped, offered for one tap (M21-T3)."""

    regimen_id: uuid.UUID
    substance_name: str
    dose_text: str
    outcome: Literal["taken", "skipped"]


class ToldOut(BaseModel):
    offers: list[DoseOffer]


@router.post("/intake/told")
def read_told(body: ToldIn, db: DbDep) -> ToldOut:
    """What a message of the owner's reports of a dose on their own list, for the page
    to offer. Read by code with no model, and nothing is written: the owner's tap on an
    offer is an ordinary `POST /intake`. This is not part of the companion's path, whose
    role cannot read the list."""
    return ToldOut(
        offers=[
            DoseOffer(
                regimen_id=offer.regimen_id,
                substance_name=offer.substance_name,
                dose_text=offer.dose_text,
                outcome="skipped" if offer.outcome == intake.SKIPPED else "taken",
            )
            for offer in told.offers(db, body.text)
        ]
    )


# --- Lab results --------------------------------------------------------------


class LabCreate(BaseModel):
    at: AwareDatetime
    name: str
    # As printed. Nothing reads these.
    value: str = ""
    unit: str = ""
    range_text: str = ""
    # The type of a file to attach; the answer then says where to send it.
    content_type: str | None = None


class LabUpload(BaseModel):
    url: str
    method: str = "PUT"
    headers: dict[str, str]
    expires_in: int


class LabOut(BaseModel):
    id: uuid.UUID
    at: datetime.datetime
    name: str
    value: str
    unit: str
    range_text: str
    # A short-lived link to the attached file, once it has arrived.
    file_url: str | None
    file_mime: str | None


class LabCreated(LabOut):
    # Where to send the file; absent when none is attached.
    upload: LabUpload | None = None


class LabList(BaseModel):
    # Latest first.
    results: list[LabOut]


def _lab_out(row: LabResult, providers: Providers) -> LabOut:
    arrived = labs.has_file(row, providers.blobs)
    return LabOut(
        id=row.id,
        at=row.at,
        name=row.name,
        value=row.value,
        unit=row.unit,
        range_text=row.range_text,
        file_url=providers.blobs.signed_download_url(
            row.file_key or "", get_settings().signed_link_ttl_seconds
        )
        if arrived
        else None,
        file_mime=row.file_mime if arrived else None,
    )


@router.get("/labs")
def list_labs(db: DbDep, providers: ProvidersDep) -> LabList:
    return LabList(results=[_lab_out(row, providers) for row in labs.listing(db)])


@router.post("/labs", status_code=201)
def create_lab(body: LabCreate, auth: AuthDep, db: DbDep, providers: ProvidersDep) -> LabCreated:
    try:
        row = labs.create(
            db,
            auth.user_id,
            at=body.at,
            name=body.name,
            value=body.value,
            unit=body.unit,
            range_text=body.range_text,
            content_type=body.content_type,
        )
    except MedicationError as error:
        raise _refused(error) from error
    upload: LabUpload | None = None
    if row.file_key is not None and row.file_mime is not None:
        ttl = get_settings().signed_link_ttl_seconds
        upload = LabUpload(
            url=providers.blobs.signed_upload_url(row.file_key, row.file_mime, ttl),
            headers={"Content-Type": row.file_mime},
            expires_in=ttl,
        )
    log.info("medication.lab_created", lab_id=str(row.id), with_file=upload is not None)
    return LabCreated(**_lab_out(row, providers).model_dump(), upload=upload)


@router.delete("/labs/{lab_id}", status_code=204)
def delete_lab(lab_id: uuid.UUID, db: DbDep, providers: ProvidersDep) -> None:
    try:
        labs.remove(db, labs.get(db, lab_id), providers.blobs)
    except MedicationError as error:
        raise _refused(error) from error
    log.info("medication.lab_removed", lab_id=str(lab_id))


# --- For the prescriber ---------------------------------------------------------


class RegimenHistoryOut(BaseModel):
    """One regimen over the period, and what was logged for it. Counts only: nothing
    here is a rate or a judgement, and a dose with nothing logged is only that."""

    substance_name: str
    substance_kind: SubstanceKind
    form: str
    dose_text: str
    schedule: Schedule
    started_on: datetime.date
    ended_on: datetime.date | None
    reason_text: str
    prescriber: str
    # Doses the schedule asked for inside the period; 0 when taken as needed.
    scheduled: int
    taken: int
    skipped: int
    late: int
    nothing_logged: int


class CheckInHistoryOut(BaseModel):
    at: datetime.datetime
    mood: int
    energy: int
    sleep_hours: float | None
    sleep_quality: int | None


class MedicationExport(BaseModel):
    """The history for a prescriber (plan v2 section 9.6): regimens, what was logged
    and the check-ins of a period. The numbers of a check-in only, never its note."""

    period_from: datetime.date
    period_to: datetime.date
    regimens: list[RegimenHistoryOut]
    # Oldest first.
    check_ins: list[CheckInHistoryOut]


@router.get("/medication/export")
def get_export(
    db: DbDep,
    period_from: datetime.date,
    period_to: datetime.date,
    utc_offset_minutes: Annotated[int, Query(ge=-840, le=840)] = 0,
) -> MedicationExport:
    """Built when asked for and kept nowhere. The page prints it."""
    try:
        found = history.build(db, period_from, period_to, utc_offset_minutes)
    except MedicationError as error:
        raise _refused(error) from error
    log.info("medication.export_read", regimens=len(found.regimens))
    return MedicationExport(
        period_from=found.start,
        period_to=found.end,
        regimens=[
            RegimenHistoryOut(
                substance_name=row.substance.name,
                substance_kind=row.substance.kind,
                form=row.substance.form,
                dose_text=row.regimen.dose_text,
                schedule=Schedule(**row.regimen.schedule),
                started_on=row.regimen.started_on,
                ended_on=row.regimen.ended_on,
                reason_text=row.regimen.reason_text,
                prescriber=row.regimen.prescriber,
                scheduled=row.scheduled,
                taken=row.taken,
                skipped=row.skipped,
                late=row.late,
                nothing_logged=row.nothing_logged,
            )
            for row in found.regimens
        ],
        check_ins=[
            CheckInHistoryOut(
                at=row.at,
                mood=row.mood,
                energy=row.energy,
                sleep_hours=row.sleep_hours,
                sleep_quality=row.sleep_quality,
            )
            for row in found.check_ins
        ],
    )
