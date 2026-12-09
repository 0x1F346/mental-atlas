"""Therapy appointments: when the owner sees their therapist.

An appointment is the owner's own record. It may point at the recording of that
session once one is uploaded, and it carries the notes the owner wants to take along.
Nothing here reads the atlas, and nothing is inferred from an appointment: whether
one was kept is not stored and not shown (rule 17).
"""

import datetime
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from atlas.db.models import Insight, Run, Source, TherapyAppointment
from atlas.domain.generated.vocabulary import SourceKind
from atlas.therapy.errors import TherapyError

MAX_NOTES_CHARS = 8000
MAX_BRIEF_CHARS = 20000
# How far ahead an appointment counts as coming up, for the home page.
SOON = datetime.timedelta(days=7)


def _aware(at: datetime.datetime) -> datetime.datetime:
    if at.tzinfo is None:
        raise TherapyError("time_needs_zone", "Give the time with its time zone.")
    return at


def _notes(notes: str) -> str:
    if len(notes) > MAX_NOTES_CHARS:
        raise TherapyError("notes_too_long", "Those notes are too long.")
    return notes.strip()


def _session_source(session: Session, source_id: uuid.UUID, keep: uuid.UUID | None) -> uuid.UUID:
    """A source that can be an appointment's recording: a therapy session of the
    owner's that no other appointment already has."""
    source = session.get(Source, source_id)
    if source is None:
        raise TherapyError("source_not_found", "No such source.", status=404)
    if source.kind != SourceKind.THERAPY_SESSION.value:
        raise TherapyError("not_a_session", "Only a therapy session can go with an appointment.")
    taken = session.scalar(
        select(TherapyAppointment.id).where(TherapyAppointment.source_id == source_id)
    )
    if taken is not None and taken != keep:
        raise TherapyError(
            "session_taken", "That session already goes with another appointment.", status=409
        )
    return source.id


def get(session: Session, appointment_id: uuid.UUID) -> TherapyAppointment:
    row = session.get(TherapyAppointment, appointment_id)
    if row is None:
        raise TherapyError("appointment_not_found", "No such appointment.", status=404)
    return row


def create(
    session: Session,
    user_id: uuid.UUID,
    *,
    at: datetime.datetime,
    notes_for_session: str = "",
    source_id: uuid.UUID | None = None,
) -> TherapyAppointment:
    row = TherapyAppointment(
        user_id=user_id, at=_aware(at), notes_for_session=_notes(notes_for_session)
    )
    if source_id is not None:
        row.source_id = _session_source(session, source_id, None)
    session.add(row)
    session.flush()
    return row


def change(
    session: Session,
    row: TherapyAppointment,
    *,
    at: datetime.datetime | None = None,
    notes_for_session: str | None = None,
    source_id: uuid.UUID | None = None,
    clear_source: bool = False,
) -> TherapyAppointment:
    if at is not None:
        row.at = _aware(at)
    if notes_for_session is not None:
        row.notes_for_session = _notes(notes_for_session)
    if clear_source:
        row.source_id = None
    elif source_id is not None:
        row.source_id = _session_source(session, source_id, row.id)
    row.updated_at = session.scalar(select(func.now())) or row.updated_at
    session.flush()
    return row


def set_brief_text(
    session: Session, row: TherapyAppointment, text: str | None
) -> TherapyAppointment:
    """Keep the owner's own version of the brief, or put it aside with None so that
    what the atlas gives is shown again."""
    if text is not None and len(text) > MAX_BRIEF_CHARS:
        raise TherapyError("brief_too_long", "That brief is too long.")
    # Read the time first: a query flushes, and the two columns must change together.
    edited_at = None if text is None else session.scalar(select(func.now()))
    row.brief_text = text
    row.brief_edited_at = edited_at
    session.flush()
    return row


def remove(session: Session, row: TherapyAppointment) -> None:
    if row.brief_insight_id is not None:
        # The brief built for it goes with it, and so does the run that wrote it.
        session.execute(
            delete(Run).where(
                Run.id.in_(select(Insight.run_id).where(Insight.id == row.brief_insight_id))
            )
        )
    session.delete(row)
    session.flush()


def listing(session: Session) -> list[TherapyAppointment]:
    """Every appointment, latest first."""
    return list(
        session.scalars(
            select(TherapyAppointment).order_by(
                TherapyAppointment.at.desc(), TherapyAppointment.id.desc()
            )
        )
    )


def next_one(session: Session, now: datetime.datetime) -> TherapyAppointment | None:
    """The next appointment, however far off."""
    return session.scalars(
        select(TherapyAppointment)
        .where(TherapyAppointment.at >= now)
        .order_by(TherapyAppointment.at, TherapyAppointment.id)
        .limit(1)
    ).first()


def coming_up(session: Session, now: datetime.datetime) -> TherapyAppointment | None:
    """The next appointment, if it is within a week."""
    return session.scalars(
        select(TherapyAppointment)
        .where(TherapyAppointment.at >= now, TherapyAppointment.at < now + SOON)
        .order_by(TherapyAppointment.at, TherapyAppointment.id)
        .limit(1)
    ).first()
