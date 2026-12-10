"""The history for a prescriber (M21-T4; plan v2 section 9.6).

Over a period the owner chooses: every regimen in force, what was logged for each,
and the check-ins. It is a plain record for the owner to print and hand over. Code
counts what was logged and how many doses the schedule asked for, and stops there:
no percentage, no judgement, no reading of a dose, and nothing written by a model.
A dose with nothing logged is counted as "nothing logged", which is all that is
known about it.
"""

import datetime
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import CheckIn, IntakeEvent, Regimen, Substance
from atlas.medication import intake, regimens
from atlas.medication.errors import MedicationError

MAX_DAYS = 366
DAY = datetime.timedelta(days=1)


@dataclass(frozen=True)
class RegimenHistory:
    regimen: Regimen
    substance: Substance
    # Doses the schedule asked for inside the period; 0 for a regimen as needed.
    scheduled: int
    taken: int
    skipped: int
    late: int
    # Scheduled doses of the period that have nothing logged.
    nothing_logged: int


@dataclass(frozen=True)
class History:
    start: datetime.date
    end: datetime.date
    regimens: list[RegimenHistory]
    check_ins: list[CheckIn]


def build(
    session: Session, start: datetime.date, end: datetime.date, utc_offset_minutes: int = 0
) -> History:
    """The history from `start` to `end`, both days included, with days counted on
    the owner's own clock (`utc_offset_minutes` east of UTC)."""
    if end < start:
        raise MedicationError("dates_out_of_order", "The period cannot end before it starts.")
    if (end - start).days >= MAX_DAYS:
        raise MedicationError("period_too_long", "Choose a period of a year or less.")
    if not -14 * 60 <= utc_offset_minutes <= 14 * 60:
        raise MedicationError("offset_invalid", "No such time zone offset.")
    zone = datetime.timezone(datetime.timedelta(minutes=utc_offset_minutes))
    first = datetime.datetime.combine(start, datetime.time(), tzinfo=zone)
    after = datetime.datetime.combine(end + DAY, datetime.time(), tzinfo=zone)

    rows = list(
        session.execute(
            select(Regimen, Substance)
            .join(Substance, Substance.id == Regimen.substance_id)
            .where(Regimen.started_on <= end)
            .where(Regimen.ended_on.is_(None) | (Regimen.ended_on >= start))
            .order_by(func.lower(Substance.name), Regimen.started_on, Regimen.id)
        )
    )
    when = func.coalesce(IntakeEvent.due_at, IntakeEvent.at)
    counted: dict[tuple[object, str, bool], int] = {
        (regimen_id, outcome, has_due): count
        for regimen_id, outcome, has_due, count in session.execute(
            select(
                IntakeEvent.regimen_id,
                IntakeEvent.outcome,
                IntakeEvent.due_at.is_not(None),
                func.count(),
            )
            .where(when >= first, when < after)
            .group_by(IntakeEvent.regimen_id, IntakeEvent.outcome, IntakeEvent.due_at.is_not(None))
        )
    }

    histories = []
    for regimen, substance in rows:
        scheduled = 0
        day = max(start, regimen.started_on)
        last = min(end, regimen.ended_on or end)
        while day <= last:
            scheduled += len(regimens.times_on(regimen, day))
            day += DAY

        def logged(outcome: str, regimen_id: object = regimen.id) -> int:
            return counted.get((regimen_id, outcome, True), 0) + counted.get(
                (regimen_id, outcome, False), 0
            )

        answered = sum(counted.get((regimen.id, outcome, True), 0) for outcome in intake.OUTCOMES)
        histories.append(
            RegimenHistory(
                regimen=regimen,
                substance=substance,
                scheduled=scheduled,
                taken=logged(intake.TAKEN),
                skipped=logged(intake.SKIPPED),
                late=logged(intake.LATE),
                nothing_logged=max(0, scheduled - answered),
            )
        )
    check_ins = list(
        session.scalars(
            select(CheckIn)
            .where(CheckIn.at >= first, CheckIn.at < after)
            .order_by(CheckIn.at, CheckIn.id)
        )
    )
    return History(start=start, end=end, regimens=histories, check_ins=check_ins)
