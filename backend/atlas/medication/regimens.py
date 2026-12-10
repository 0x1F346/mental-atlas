"""Substances and regimens: what the owner takes, and how (plan v2 section 9.6).

Everything here is stored as the owner gave it. The dose is text and stays text:
nothing parses it, converts it or compares two of them. A regimen that has ended is
kept, so the history of what was taken when stays whole. The app carries no
interaction data and gives no advice; nothing here reads a name to look anything up.
"""

import datetime
import re
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from atlas.db.models import Regimen, Substance
from atlas.medication.errors import MedicationError

KINDS = ("medication", "supplement", "hormone", "other")
DAILY, WEEKLY, AS_NEEDED = "daily", "weekly", "as_needed"
MAX_NAME_CHARS = 120
MAX_DOSE_CHARS = 200
MAX_TEXT_CHARS = 2000
MAX_TIMES = 12
_TIME = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _name(name: str) -> str:
    cleaned = " ".join(name.split())
    if not cleaned:
        raise MedicationError("name_missing", "Give it a name.")
    if len(cleaned) > MAX_NAME_CHARS:
        raise MedicationError("name_too_long", f"Keep the name under {MAX_NAME_CHARS} characters.")
    return cleaned


def _short(text: str, code: str) -> str:
    if len(text) > MAX_NAME_CHARS:
        raise MedicationError(code, f"Keep it under {MAX_NAME_CHARS} characters.")
    return text.strip()


def _long(text: str, code: str) -> str:
    if len(text) > MAX_TEXT_CHARS:
        raise MedicationError(code, f"Keep it under {MAX_TEXT_CHARS} characters.")
    return text.strip()


def _dose(dose_text: str) -> str:
    """The dose exactly as typed. It is only refused when empty or too long."""
    if not dose_text.strip():
        raise MedicationError("dose_missing", "Write the dose as you would say it.")
    if len(dose_text) > MAX_DOSE_CHARS:
        raise MedicationError("dose_too_long", f"Keep the dose under {MAX_DOSE_CHARS} characters.")
    return dose_text


def clean_schedule(schedule: dict[str, Any]) -> dict[str, Any]:
    """A schedule in its stored form: daily at some times, weekly on some days at some
    times, or as needed. Times are the owner's own clock times, kept as text."""
    kind = schedule.get("kind")
    if kind == AS_NEEDED:
        return {"kind": AS_NEEDED}
    if kind not in (DAILY, WEEKLY):
        raise MedicationError("schedule_unknown", "Choose daily, weekly or as needed.")
    times = schedule.get("times") or []
    if (
        not isinstance(times, list)
        or not times
        or len(times) > MAX_TIMES
        or not all(isinstance(time, str) and _TIME.match(time) for time in times)
    ):
        raise MedicationError("times_invalid", "Give one or more times of day, as 08:00.")
    cleaned: dict[str, Any] = {"kind": kind, "times": sorted(set(times))}
    if kind == WEEKLY:
        weekdays = schedule.get("weekdays") or []
        if (
            not isinstance(weekdays, list)
            or not weekdays
            or not all(isinstance(day, int) and 0 <= day <= 6 for day in weekdays)
        ):
            raise MedicationError("weekdays_invalid", "Choose one or more days of the week.")
        cleaned["weekdays"] = sorted(set(weekdays))
    return cleaned


def _now(session: Session) -> datetime.datetime:
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return now


# --- Substances ---------------------------------------------------------------


def get_substance(session: Session, substance_id: uuid.UUID) -> Substance:
    row = session.get(Substance, substance_id)
    if row is None:
        raise MedicationError("substance_not_found", "No such entry.", status=404)
    return row


def _taken(session: Session, name: str, keep: uuid.UUID | None) -> None:
    found = session.scalar(select(Substance.id).where(func.lower(Substance.name) == name.lower()))
    if found is not None and found != keep:
        raise MedicationError("substance_exists", "That name is already on the list.", status=409)


def create_substance(
    session: Session,
    user_id: uuid.UUID,
    *,
    name: str,
    kind: str = "medication",
    form: str = "",
    notes: str = "",
) -> Substance:
    if kind not in KINDS:
        raise MedicationError("kind_unknown", "No such kind.")
    cleaned = _name(name)
    _taken(session, cleaned, None)
    row = Substance(
        user_id=user_id,
        name=cleaned,
        kind=kind,
        form=_short(form, "form_too_long"),
        notes=_long(notes, "notes_too_long"),
    )
    session.add(row)
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError as error:
        raise MedicationError(
            "substance_exists", "That name is already on the list.", status=409
        ) from error
    return row


def change_substance(
    session: Session,
    row: Substance,
    *,
    name: str | None = None,
    kind: str | None = None,
    form: str | None = None,
    notes: str | None = None,
) -> Substance:
    if name is not None:
        cleaned = _name(name)
        _taken(session, cleaned, row.id)
        row.name = cleaned
    if kind is not None:
        if kind not in KINDS:
            raise MedicationError("kind_unknown", "No such kind.")
        row.kind = kind
    if form is not None:
        row.form = _short(form, "form_too_long")
    if notes is not None:
        row.notes = _long(notes, "notes_too_long")
    row.updated_at = _now(session)
    session.flush()
    return row


def remove_substance(session: Session, row: Substance) -> None:
    """Remove an entry made by mistake. Its regimens and what was logged for them go
    with it; to keep the history, end the regimen instead."""
    session.delete(row)
    session.flush()


def substances(session: Session) -> list[Substance]:
    return list(session.scalars(select(Substance).order_by(func.lower(Substance.name))))


# --- Regimens -----------------------------------------------------------------


def get(session: Session, regimen_id: uuid.UUID) -> Regimen:
    row = session.get(Regimen, regimen_id)
    if row is None:
        raise MedicationError("regimen_not_found", "No such regimen.", status=404)
    return row


def _dates(started_on: datetime.date, ended_on: datetime.date | None) -> None:
    if ended_on is not None and ended_on < started_on:
        raise MedicationError("dates_out_of_order", "It cannot end before it started.")


def create(
    session: Session,
    user_id: uuid.UUID,
    *,
    substance_id: uuid.UUID,
    dose_text: str,
    schedule: dict[str, Any],
    started_on: datetime.date,
    ended_on: datetime.date | None = None,
    reason_text: str = "",
    prescriber: str = "",
    replaces: uuid.UUID | None = None,
) -> Regimen:
    """A new regimen. With `replaces`, the earlier regimen of the same substance ends
    the day before this one starts: a change of dose, with both kept."""
    substance = get_substance(session, substance_id)
    _dates(started_on, ended_on)
    if replaces is not None:
        earlier = get(session, replaces)
        if earlier.substance_id != substance.id:
            raise MedicationError("not_the_same_substance", "That regimen is of something else.")
        if earlier.ended_on is not None and earlier.ended_on < started_on:
            pass  # It had already ended; nothing to do.
        else:
            if started_on < earlier.started_on:
                raise MedicationError(
                    "dates_out_of_order", "The change cannot start before what it replaces."
                )
            # Its last day is the day before, or its own first day when both are one day.
            earlier.ended_on = max(earlier.started_on, started_on - datetime.timedelta(days=1))
            earlier.updated_at = _now(session)
    row = Regimen(
        user_id=user_id,
        substance_id=substance.id,
        dose_text=_dose(dose_text),
        schedule=clean_schedule(schedule),
        started_on=started_on,
        ended_on=ended_on,
        reason_text=_long(reason_text, "reason_too_long"),
        prescriber=_short(prescriber, "prescriber_too_long"),
    )
    session.add(row)
    session.flush()
    return row


def change(
    session: Session,
    row: Regimen,
    *,
    dose_text: str | None = None,
    schedule: dict[str, Any] | None = None,
    started_on: datetime.date | None = None,
    ended_on: datetime.date | None = None,
    clear_end: bool = False,
    reason_text: str | None = None,
    prescriber: str | None = None,
) -> Regimen:
    """Correct a regimen, or end it. A change of dose that should stay in the history
    is a new regimen that replaces this one, not a correction here."""
    if dose_text is not None:
        row.dose_text = _dose(dose_text)
    if schedule is not None:
        row.schedule = clean_schedule(schedule)
    if started_on is not None:
        row.started_on = started_on
    if clear_end:
        row.ended_on = None
    elif ended_on is not None:
        row.ended_on = ended_on
    _dates(row.started_on, row.ended_on)
    if reason_text is not None:
        row.reason_text = _long(reason_text, "reason_too_long")
    if prescriber is not None:
        row.prescriber = _short(prescriber, "prescriber_too_long")
    row.updated_at = _now(session)
    session.flush()
    return row


def remove(session: Session, row: Regimen) -> None:
    """Remove a regimen entered by mistake, with what was logged for it."""
    session.delete(row)
    session.flush()


def listing(session: Session) -> list[Regimen]:
    """Every regimen: the ones still running first, then by when they started, latest
    first."""
    return list(
        session.scalars(
            select(Regimen).order_by(
                Regimen.ended_on.is_not(None), Regimen.started_on.desc(), Regimen.id.desc()
            )
        )
    )


def runs_on(row: Regimen, day: datetime.date) -> bool:
    """Whether the regimen is in force on a day. The day it ends is its last."""
    return row.started_on <= day and (row.ended_on is None or day <= row.ended_on)


def times_on(row: Regimen, day: datetime.date) -> list[str]:
    """The times of day the regimen asks for on a day; none when it is as needed, not
    in force, or not due on that day of the week."""
    if not runs_on(row, day) or row.schedule.get("kind") == AS_NEEDED:
        return []
    if row.schedule.get("kind") == WEEKLY and day.weekday() not in row.schedule["weekdays"]:
        return []
    return list(row.schedule["times"])
