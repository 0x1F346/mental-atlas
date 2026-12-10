"""What the owner logged for a dose, and the list for one day (plan v2 section 9.6).

An intake event is written by the owner's own tap and by nothing else: no model and
no job writes one (rule 15). The outcome is theirs too: `late` is what the owner
chose, never something the app worked out from a clock. A dose with nothing logged
is shown with nothing, and is never called missed (rule 17).
"""

import datetime
import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import IntakeEvent, Regimen, Substance
from atlas.medication import regimens
from atlas.medication.errors import MedicationError

TAKEN, SKIPPED, LATE = "taken", "skipped", "late"
OUTCOMES = (TAKEN, SKIPPED, LATE)
MAX_NOTE_CHARS = 500
DAY = datetime.timedelta(days=1)


def _aware(at: datetime.datetime) -> datetime.datetime:
    if at.tzinfo is None:
        raise MedicationError("time_needs_zone", "Give the time with its time zone.")
    return at


def get(session: Session, event_id: uuid.UUID) -> IntakeEvent:
    row = session.get(IntakeEvent, event_id)
    if row is None:
        raise MedicationError("intake_not_found", "Nothing was logged there.", status=404)
    return row


def log(
    session: Session,
    user_id: uuid.UUID,
    *,
    regimen_id: uuid.UUID,
    outcome: str,
    due_at: datetime.datetime | None = None,
    at: datetime.datetime | None = None,
    note: str = "",
) -> IntakeEvent:
    """Log one dose. Logging a scheduled dose again changes what was logged for it;
    a dose with no due time (taken as needed) is a new row each time."""
    regimen = regimens.get(session, regimen_id)
    if outcome not in OUTCOMES:
        raise MedicationError("outcome_unknown", "Choose taken, skipped or late.")
    if len(note) > MAX_NOTE_CHARS:
        raise MedicationError("note_too_long", f"Keep the note under {MAX_NOTE_CHARS} characters.")
    now = session.scalar(select(func.now()))
    assert now is not None
    when = _aware(at) if at is not None else now
    row: IntakeEvent | None = None
    if due_at is not None:
        row = session.scalars(
            select(IntakeEvent).where(
                IntakeEvent.regimen_id == regimen.id, IntakeEvent.due_at == _aware(due_at)
            )
        ).first()
    if row is None:
        row = IntakeEvent(user_id=user_id, regimen_id=regimen.id, due_at=due_at)
        session.add(row)
    row.outcome, row.at, row.note = outcome, when, note.strip()
    session.flush()
    return row


def remove(session: Session, row: IntakeEvent) -> None:
    """Take back a tap."""
    session.delete(row)
    session.flush()


@dataclass(frozen=True)
class Slot:
    """One scheduled dose of a day, and what the owner logged for it, if anything."""

    regimen: Regimen
    substance: Substance
    time: str
    due_at: datetime.datetime
    intake: IntakeEvent | None


@dataclass(frozen=True)
class AsNeeded:
    """What the owner logged of a regimen that day without a scheduled time: every
    regimen taken as needed, and a scheduled one when something was logged beside
    its times."""

    regimen: Regimen
    substance: Substance
    intakes: list[IntakeEvent] = field(default_factory=list)


@dataclass(frozen=True)
class Day:
    day: datetime.date
    slots: list[Slot]
    as_needed: list[AsNeeded]


def due_at(day_start: datetime.datetime, time: str) -> datetime.datetime:
    """The moment a clock time falls on the day that starts at `day_start`."""
    hours, minutes = time.split(":")
    return day_start + datetime.timedelta(hours=int(hours), minutes=int(minutes))


def for_day(
    session: Session, day_start: datetime.datetime, day: datetime.date | None = None
) -> Day:
    """What is due on one day of the owner's, in order of time. `day_start` is the
    owner's own midnight and `day` its date on their calendar; without `day`, the
    date is read from `day_start` in the zone it was given with."""
    start = _aware(day_start)
    day = day or start.date()
    rows = list(
        session.execute(
            select(Regimen, Substance)
            .join(Substance, Substance.id == Regimen.substance_id)
            .where(Regimen.started_on <= day)
            .where(Regimen.ended_on.is_(None) | (Regimen.ended_on >= day))
            .order_by(func.lower(Substance.name), Regimen.id)
        )
    )
    ids = [regimen.id for regimen, _ in rows]
    logged = (
        list(
            session.scalars(
                select(IntakeEvent)
                .where(IntakeEvent.regimen_id.in_(ids))
                .where(
                    (IntakeEvent.due_at >= start) & (IntakeEvent.due_at < start + DAY)
                    | IntakeEvent.due_at.is_(None)
                    & (IntakeEvent.at >= start)
                    & (IntakeEvent.at < start + DAY)
                )
                .order_by(IntakeEvent.at, IntakeEvent.id)
            )
        )
        if ids
        else []
    )
    by_due = {(row.regimen_id, row.due_at): row for row in logged if row.due_at is not None}
    slots: list[Slot] = []
    as_needed: list[AsNeeded] = []
    for regimen, substance in rows:
        mine = [r for r in logged if r.regimen_id == regimen.id and r.due_at is None]
        if regimen.schedule.get("kind") == regimens.AS_NEEDED:
            as_needed.append(AsNeeded(regimen, substance, mine))
            continue
        if mine:
            as_needed.append(AsNeeded(regimen, substance, mine))
        for time in regimens.times_on(regimen, day):
            due = due_at(start, time)
            slots.append(Slot(regimen, substance, time, due, by_due.get((regimen.id, due))))
    slots.sort(key=lambda slot: (slot.time, slot.substance.name.lower(), str(slot.regimen.id)))
    return Day(day=day, slots=slots, as_needed=as_needed)


def anything_open(
    session: Session, day_start: datetime.datetime, day: datetime.date | None = None
) -> bool:
    """Whether a scheduled dose of the day has nothing logged yet."""
    return any(slot.intake is None for slot in for_day(session, day_start, day).slots)
