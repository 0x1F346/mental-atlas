"""The therapy hub (plan v2 sections 7 and 9.4): appointments and homework.

Both are the owner's own records, written by the API as given. No model is involved
in any route here, and nothing here writes the atlas.
"""

import datetime
import uuid
from typing import Literal

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel, Field, model_validator
from sqlalchemy import select

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.db.models import HomeworkItem, Source, TherapyAppointment
from atlas.logging import get_logger
from atlas.therapy import appointments, homework
from atlas.therapy.errors import TherapyError

router = APIRouter(tags=["therapy"])
log = get_logger("atlas.api.therapy")

HomeworkState = Literal["proposed", "open", "done", "dropped"]
HomeworkOrigin = Literal["owner", "intention", "therapist"]


def _refused(error: TherapyError) -> ApiError:
    return ApiError(error.status, error.code, error.message)


# --- Appointments -------------------------------------------------------------


class AppointmentCreate(BaseModel):
    # With its time zone: a time without one would be read as the server's.
    at: AwareDatetime
    notes_for_session: str = ""
    # The recording of this session, if it is already a source.
    source_id: uuid.UUID | None = None


class AppointmentEdit(BaseModel):
    """A change to an appointment. Give at least one field. `source_id: null` takes
    the recording off the appointment; leaving it out keeps what is there."""

    at: AwareDatetime | None = None
    notes_for_session: str | None = None
    source_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def something(self) -> "AppointmentEdit":
        if not self.model_fields_set & {"at", "notes_for_session", "source_id"}:
            raise ValueError("give a time, notes or a session")
        return self


class AppointmentOut(BaseModel):
    id: uuid.UUID
    at: datetime.datetime
    notes_for_session: str
    # The recording of this session and its title, once there is one.
    source_id: uuid.UUID | None
    source_title: str | None


class AppointmentList(BaseModel):
    # Latest first.
    appointments: list[AppointmentOut]


def _appointments_out(db: DbDep, rows: list[TherapyAppointment]) -> list[AppointmentOut]:
    wanted = [row.source_id for row in rows if row.source_id is not None]
    titles: dict[uuid.UUID, str] = {}
    if wanted:
        titles = {
            source_id: title
            for source_id, title in db.execute(
                select(Source.id, Source.title).where(Source.id.in_(wanted))
            )
        }
    return [
        AppointmentOut(
            id=row.id,
            at=row.at,
            notes_for_session=row.notes_for_session,
            source_id=row.source_id,
            source_title=titles.get(row.source_id) if row.source_id else None,
        )
        for row in rows
    ]


@router.get("/therapy/appointments")
def list_appointments(db: DbDep) -> AppointmentList:
    return AppointmentList(appointments=_appointments_out(db, appointments.listing(db)))


@router.post("/therapy/appointments", status_code=201)
def create_appointment(body: AppointmentCreate, auth: AuthDep, db: DbDep) -> AppointmentOut:
    try:
        row = appointments.create(
            db,
            auth.user_id,
            at=body.at,
            notes_for_session=body.notes_for_session,
            source_id=body.source_id,
        )
    except TherapyError as error:
        raise _refused(error) from error
    log.info("therapy.appointment_created", appointment_id=str(row.id))
    return _appointments_out(db, [row])[0]


@router.patch("/therapy/appointments/{appointment_id}")
def edit_appointment(appointment_id: uuid.UUID, body: AppointmentEdit, db: DbDep) -> AppointmentOut:
    try:
        row = appointments.change(
            db,
            appointments.get(db, appointment_id),
            at=body.at,
            notes_for_session=body.notes_for_session,
            source_id=body.source_id,
            clear_source="source_id" in body.model_fields_set and body.source_id is None,
        )
    except TherapyError as error:
        raise _refused(error) from error
    return _appointments_out(db, [row])[0]


@router.delete("/therapy/appointments/{appointment_id}", status_code=204)
def delete_appointment(appointment_id: uuid.UUID, db: DbDep) -> None:
    try:
        appointments.remove(db, appointments.get(db, appointment_id))
    except TherapyError as error:
        raise _refused(error) from error
    log.info("therapy.appointment_removed", appointment_id=str(appointment_id))


# --- Homework -----------------------------------------------------------------


class HomeworkCreate(BaseModel):
    text: str = Field(min_length=1)
    due_on: datetime.date | None = None


class HomeworkEdit(BaseModel):
    """A change to one item. Give at least one field. `due_on: null` takes the date
    off; leaving it out keeps what is there."""

    text: str | None = Field(default=None, min_length=1)
    due_on: datetime.date | None = None
    # Accept a proposal (`open`), finish (`done`), drop, or take up again (`open`).
    state: Literal["open", "done", "dropped"] | None = None

    @model_validator(mode="after")
    def something(self) -> "HomeworkEdit":
        if not self.model_fields_set & {"text", "due_on", "state"}:
            raise ValueError("give a text, a date or a state")
        return self


class HomeworkOut(BaseModel):
    id: uuid.UUID
    text: str
    state: HomeworkState
    origin: HomeworkOrigin
    due_on: datetime.date | None
    done_at: datetime.datetime | None
    # The session a proposed item came from, while that session exists.
    from_source_id: uuid.UUID | None


class HomeworkList(BaseModel):
    # What waits for the owner first, then what is open, then what is done or dropped.
    homework: list[HomeworkOut]


def _homework_out(row: HomeworkItem) -> HomeworkOut:
    return HomeworkOut.model_validate(row, from_attributes=True)


@router.get("/homework")
def list_homework(db: DbDep, state: HomeworkState | None = None) -> HomeworkList:
    return HomeworkList(homework=[_homework_out(row) for row in homework.listing(db, state)])


@router.post("/homework", status_code=201)
def create_homework(body: HomeworkCreate, auth: AuthDep, db: DbDep) -> HomeworkOut:
    try:
        row = homework.create(db, auth.user_id, text=body.text, due_on=body.due_on)
    except TherapyError as error:
        raise _refused(error) from error
    # Never the text: only that one was made.
    log.info("therapy.homework_created", homework_id=str(row.id))
    return _homework_out(row)


@router.patch("/homework/{homework_id}")
def edit_homework(homework_id: uuid.UUID, body: HomeworkEdit, db: DbDep) -> HomeworkOut:
    try:
        row = homework.change(
            db,
            homework.get(db, homework_id),
            text=body.text,
            due_on=body.due_on,
            clear_due="due_on" in body.model_fields_set and body.due_on is None,
            state=body.state,
        )
    except TherapyError as error:
        raise _refused(error) from error
    log.info("therapy.homework_changed", homework_id=str(row.id), state=row.state)
    return _homework_out(row)


@router.delete("/homework/{homework_id}", status_code=204)
def delete_homework(homework_id: uuid.UUID, db: DbDep) -> None:
    try:
        homework.remove(db, homework.get(db, homework_id))
    except TherapyError as error:
        raise _refused(error) from error
    log.info("therapy.homework_removed", homework_id=str(homework_id))
