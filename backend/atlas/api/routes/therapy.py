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
from atlas.api.routes.insights import InsightOut, cited_out, insight_out
from atlas.api.routes.map import GraphDep
from atlas.db.models import (
    HomeworkItem,
    Insight,
    Segment,
    Source,
    TherapyAppointment,
    TherapyFlag,
)
from atlas.domain.generated.vocabulary import SpeakerRole
from atlas.graph.store import GraphStore
from atlas.insights import brief as brief_job
from atlas.insights import runner as insights
from atlas.logging import get_logger
from atlas.therapy import appointments, flags, homework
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


# --- The brief before a session ---------------------------------------------------


class BriefOut(BaseModel):
    """The brief for one appointment (plan v2 section 9.4, "Before a session")."""

    appointment: AppointmentOut
    # What the worker built from the atlas, each line with what it rests on. None
    # until it has been built, and when the atlas had nothing to say.
    built: InsightOut | None
    built_at: datetime.datetime | None
    # A build is waiting or being worked on.
    pending: bool
    # The owner's own version, once they have edited it. It is shown and printed in
    # place of the built one, and no job writes it.
    text: str | None
    edited_at: datetime.datetime | None


class BriefAsk(BaseModel):
    appointment_id: uuid.UUID


class BriefText(BaseModel):
    appointment_id: uuid.UUID
    # None puts the owner's version aside, so what the atlas gives is shown again.
    text: str | None


def _brief_out(db: DbDep, graph: GraphStore, row: TherapyAppointment) -> BriefOut:
    built = db.get(Insight, row.brief_insight_id) if row.brief_insight_id is not None else None
    return BriefOut(
        appointment=_appointments_out(db, [row])[0],
        built=insight_out(db, graph, built) if built is not None else None,
        built_at=row.brief_built_at,
        pending=insights.pending(db, brief_job.KIND, (insights.APPOINTMENT_KEY, row.id)),
        text=row.brief_text,
        edited_at=row.brief_edited_at,
    )


def _appointment_for_brief(db: DbDep, appointment_id: uuid.UUID | None) -> TherapyAppointment:
    if appointment_id is not None:
        try:
            return appointments.get(db, appointment_id)
        except TherapyError as error:
            raise _refused(error) from error
    row = appointments.next_one(db, datetime.datetime.now(datetime.UTC))
    if row is None:
        raise ApiError(404, "no_appointment", "There is no appointment ahead.")
    return row


@router.get("/therapy/brief")
def get_brief(db: DbDep, graph: GraphDep, appointment_id: uuid.UUID | None = None) -> BriefOut:
    """The brief for an appointment; without one named, for the next appointment."""
    return _brief_out(db, graph, _appointment_for_brief(db, appointment_id))


@router.post("/therapy/brief", status_code=202)
def build_brief(body: BriefAsk, auth: AuthDep, db: DbDep, graph: GraphDep) -> BriefOut:
    """Ask the worker to build the brief from the atlas as it is now. The owner's own
    version is left as it is."""
    row = _appointment_for_brief(db, body.appointment_id)
    queued = insights.enqueue_brief(db, auth.user_id, row.id)
    log.info("therapy.brief_asked", appointment_id=str(row.id), queued=queued)
    return _brief_out(db, graph, row)


@router.put("/therapy/brief")
def write_brief(body: BriefText, db: DbDep, graph: GraphDep) -> BriefOut:
    """Keep the owner's own version of the brief, or put it aside."""
    row = _appointment_for_brief(db, body.appointment_id)
    try:
        appointments.set_brief_text(db, row, body.text)
    except TherapyError as error:
        raise _refused(error) from error
    return _brief_out(db, graph, row)


# --- Things to bring to therapy -----------------------------------------------------

FlagKind = Literal["node", "edge", "statement", "derived", "insight"]


class FlagPut(BaseModel):
    target_kind: FlagKind
    target_id: uuid.UUID
    # For a line of a summary: which line, counted from 0.
    part: int | None = Field(default=None, ge=0)
    # Left out: the note on an existing flag is kept.
    note: str | None = None


class FlagEdit(BaseModel):
    note: str | None = None
    # True once it has been brought up: the flag leaves the list.
    resolved: bool | None = None

    @model_validator(mode="after")
    def something(self) -> "FlagEdit":
        if self.note is None and self.resolved is None:
            raise ValueError("give a note or say it is done")
        return self


class FlagOut(BaseModel):
    id: uuid.UUID
    target_kind: FlagKind
    target_id: uuid.UUID
    part: int | None
    # The owner's own words on why. Content: never logged.
    note: str
    created_at: datetime.datetime
    # What it points at, as it is now: a concept's name, a quote, a summary's line.
    text: str
    status_line: str | None = None
    is_hypothesis: bool = False
    speaker_role: SpeakerRole | None = None
    # Where to open it: a concept on the map, a line in a transcript, a session's page.
    node_id: uuid.UUID | None = None
    edge_id: uuid.UUID | None = None
    source_id: uuid.UUID | None = None
    segment_id: uuid.UUID | None = None
    # For a flagged paragraph: the kind of insight it is in, a summary or a review.
    insight_kind: str | None = None


class FlagList(BaseModel):
    # Still to be brought up, oldest first. A flag on something deleted is not listed.
    flags: list[FlagOut]


def _flag_out(db: DbDep, graph: GraphStore, row: TherapyFlag, there: flags.Target) -> FlagOut:
    out = FlagOut(
        id=row.id,
        target_kind=row.target_kind,
        target_id=row.target_id,
        part=row.part,
        note=row.note,
        created_at=row.created_at,
        text="",
    )
    if there.paragraph is not None and there.insight is not None:
        out.text = there.paragraph.text
        out.is_hypothesis = there.paragraph.label == "hypothesis"
        out.source_id = there.insight.source_id
        out.insight_kind = there.insight.kind
        return out
    shown = cited_out(db, graph, list(there.refs))[there.refs[0]]
    out.text, out.status_line, out.is_hypothesis = (
        shown.text,
        shown.status_line,
        shown.is_hypothesis,
    )
    out.speaker_role, out.source_id, out.segment_id = (
        shown.speaker_role,
        shown.source_id,
        shown.segment_id,
    )
    if row.target_kind == "node":
        out.node_id = row.target_id
    elif row.target_kind == "edge":
        edge = graph.edge(row.target_id)
        out.edge_id, out.node_id = row.target_id, edge.from_id if edge is not None else None
    return out


@router.get("/therapy/flags")
def list_flags(db: DbDep, graph: GraphDep) -> FlagList:
    return FlagList(
        flags=[_flag_out(db, graph, row, there) for row, there in flags.open_flags(db, graph)]
    )


@router.put("/therapy/flags")
def put_flag(body: FlagPut, auth: AuthDep, db: DbDep, graph: GraphDep) -> FlagOut:
    """Flag one thing to bring to therapy. Flagging it again changes nothing but the
    note, when one is given."""
    try:
        row = flags.put(
            db,
            graph,
            auth.user_id,
            kind=body.target_kind,
            target_id=body.target_id,
            part=body.part,
            note=body.note,
        )
    except TherapyError as error:
        raise _refused(error) from error
    there = flags.target(db, graph, row.target_kind, row.target_id, row.part)
    assert there is not None
    log.info("therapy.flagged", flag_id=str(row.id), kind=row.target_kind)
    return _flag_out(db, graph, row, there)


@router.patch("/therapy/flags/{flag_id}", status_code=204)
def edit_flag(flag_id: uuid.UUID, body: FlagEdit, db: DbDep) -> None:
    try:
        flags.change(db, flags.get(db, flag_id), note=body.note, resolved=body.resolved)
    except TherapyError as error:
        raise _refused(error) from error


@router.delete("/therapy/flags/{flag_id}", status_code=204)
def delete_flag(flag_id: uuid.UUID, db: DbDep) -> None:
    try:
        flags.remove(db, flags.get(db, flag_id))
    except TherapyError as error:
        raise _refused(error) from error
    log.info("therapy.unflagged", flag_id=str(flag_id))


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
    from_source_title: str | None = None
    # For a therapist's suggestion: the transcript line it rests on, and the
    # therapist's own words there.
    from_segment_id: uuid.UUID | None = None
    from_quote: str | None = None


class HomeworkList(BaseModel):
    # What waits for the owner first, then what is open, then what is done or dropped.
    homework: list[HomeworkOut]


def _homework_list(db: DbDep, rows: list[HomeworkItem]) -> list[HomeworkOut]:
    sources = {row.from_source_id for row in rows if row.from_source_id is not None}
    segments = {row.from_segment_id for row in rows if row.from_segment_id is not None}
    titles: dict[uuid.UUID, str] = {}
    lines: dict[uuid.UUID, str] = {}
    if sources:
        titles = {
            source_id: title
            for source_id, title in db.execute(
                select(Source.id, Source.title).where(Source.id.in_(sources))
            )
        }
    if segments:
        lines = {
            segment_id: text
            for segment_id, text in db.execute(
                select(Segment.id, Segment.text).where(Segment.id.in_(segments))
            )
        }
    out = []
    for row in rows:
        item = HomeworkOut.model_validate(row, from_attributes=True)
        if row.from_source_id is not None:
            item.from_source_title = titles.get(row.from_source_id)
        line = lines.get(row.from_segment_id) if row.from_segment_id is not None else None
        if line is not None and row.from_quote_start is not None and row.from_quote_end:
            item.from_quote = line[row.from_quote_start : row.from_quote_end] or None
        out.append(item)
    return out


def _homework_out(db: DbDep, row: HomeworkItem) -> HomeworkOut:
    return _homework_list(db, [row])[0]


@router.get("/homework")
def list_homework(db: DbDep, state: HomeworkState | None = None) -> HomeworkList:
    return HomeworkList(homework=_homework_list(db, homework.listing(db, state)))


@router.post("/homework", status_code=201)
def create_homework(body: HomeworkCreate, auth: AuthDep, db: DbDep) -> HomeworkOut:
    try:
        row = homework.create(db, auth.user_id, text=body.text, due_on=body.due_on)
    except TherapyError as error:
        raise _refused(error) from error
    # Never the text: only that one was made.
    log.info("therapy.homework_created", homework_id=str(row.id))
    return _homework_out(db, row)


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
    return _homework_out(db, row)


@router.delete("/homework/{homework_id}", status_code=204)
def delete_homework(homework_id: uuid.UUID, db: DbDep) -> None:
    try:
        homework.remove(db, homework.get(db, homework_id))
    except TherapyError as error:
        raise _refused(error) from error
    log.info("therapy.homework_removed", homework_id=str(homework_id))
