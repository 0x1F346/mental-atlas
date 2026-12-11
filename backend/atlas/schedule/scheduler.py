"""Scheduled work (plan v2 sections 5 and 11, M28-T1): a `schedules` table read by the
worker. There is no cron service.

Each row names a kind of job, a cron line in UTC and the next time it is due. The
worker looks every so often; for each schedule that is due it queues one job and moves
the schedule on to its first time after now.

The catch-up rule: "A missed time runs once on the next start, never in a burst." A
schedule that came due any number of times while the worker was stopped is run once,
and its next time is counted from now, not from the times it missed.

Nothing scheduled sends anything anywhere (rule: no notification without the owner's
asking). A review is shown when the owner next opens the space.
"""

import datetime
import uuid
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from atlas.db.ids import new_id
from atlas.db.models import Job, Schedule
from atlas.db.session import anonymous_session, user_session
from atlas.logging import get_logger
from atlas.pipeline import queue
from atlas.schedule import cron

log = get_logger("atlas.schedule")

WEEKLY_REVIEW, MONTHLY_REVIEW, BACKUP = "weekly_review", "monthly_review", "backup"
KINDS = (WEEKLY_REVIEW, MONTHLY_REVIEW, BACKUP)
BACKUP_ACTION = "backup"
# Each kind's line when first made, and whether it starts switched on. Times are UTC.
# A backup writes files on the owner's machine, so it waits for the owner to turn it on.
DEFAULTS: dict[str, tuple[str, bool]] = {
    WEEKLY_REVIEW: ("0 6 * * 1", True),
    MONTHLY_REVIEW: ("0 6 1 * *", True),
    BACKUP: ("15 3 * * *", False),
}
# How many due schedules one look takes.
BATCH = 50


class ScheduleError(Exception):
    """A request about a schedule that cannot be met. `code` is safe to log."""

    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def payload_for(kind: str) -> dict[str, Any]:
    """The job a schedule of this kind queues."""
    if kind in (WEEKLY_REVIEW, MONTHLY_REVIEW):
        # The same job the owner can ask for by hand.
        return {"action": "insight", "kind": kind}
    return {"action": BACKUP_ACTION}


def _now(session: Session) -> datetime.datetime:
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return now


def ensure(session: Session, user_id: uuid.UUID) -> None:
    """Make the owner's schedules the first time they are needed. Two first visits at
    once make each once."""
    now = _now(session)
    for kind, (line, enabled) in DEFAULTS.items():
        session.execute(
            insert(Schedule)
            .values(
                id=new_id(),
                user_id=user_id,
                job_kind=kind,
                cron=line,
                next_run_at=cron.next_after(line, now),
                enabled=enabled,
            )
            .on_conflict_do_nothing(constraint="uq_schedules_kind")
        )
    session.flush()


def listing(session: Session) -> list[Schedule]:
    rows = list(session.scalars(select(Schedule)))
    rows.sort(key=lambda row: KINDS.index(row.job_kind) if row.job_kind in KINDS else len(KINDS))
    return rows


def get(session: Session, kind: str) -> Schedule:
    row = session.scalars(select(Schedule).where(Schedule.job_kind == kind)).first()
    if row is None:
        raise ScheduleError("schedule_not_found", "No such schedule.", status=404)
    return row


def change(
    session: Session, row: Schedule, *, enabled: bool | None = None, line: str | None = None
) -> Schedule:
    """Switch a schedule on or off, or give it another line. Either way its next time
    is counted from now, so switching one on never runs what was missed while off."""
    if line is not None:
        try:
            cron.parse(line)
        except cron.CronError as error:
            raise ScheduleError("cron_invalid", "That is not a time this can read.") from error
        row.cron = " ".join(line.split())
    if enabled is not None:
        row.enabled = enabled
    try:
        row.next_run_at = cron.next_after(row.cron, _now(session))
    except cron.CronError as error:
        raise ScheduleError("cron_invalid", "That line names no time.") from error
    row.updated_at = func.now()
    session.flush()
    return row


def _queued(session: Session, payload: dict[str, Any]) -> bool:
    """Whether a job like this one already waits."""
    query = select(Job.id).where(
        Job.stage == queue.ITEM_STAGE,
        Job.status == "queued",
        Job.payload["action"].astext == payload["action"],
    )
    if "kind" in payload:
        query = query.where(Job.payload["kind"].astext == payload["kind"])
    return session.scalar(query.limit(1)) is not None


def run_due(session: Session, schedule_id: uuid.UUID) -> bool:
    """Queue the job of one schedule if it is still due, and move it on. Returns
    whether a job was queued. The row is locked, so two workers queue it once."""
    row = session.get(Schedule, schedule_id, with_for_update=True)
    now = _now(session)
    if row is None or not row.enabled or row.next_run_at > now:
        return False
    payload = payload_for(row.job_kind)
    queued = False
    if not _queued(session, payload):
        queue.enqueue_item(session, row.user_id, payload)
        queued = True
    row.last_run_at = now
    # From now, not from the missed time: one run however many times were missed.
    row.next_run_at = cron.next_after(row.cron, now)
    session.flush()
    return queued


def tick() -> int:
    """One look by the worker: queue a job for every schedule that is due. Returns how
    many were queued."""
    with anonymous_session() as session:
        due = session.execute(
            text("SELECT schedule_id, user_id FROM atlas_due_schedules(:batch)"), {"batch": BATCH}
        ).all()
    queued = 0
    for schedule_id, user_id in due:
        # One schedule that cannot be run must not hold back the others.
        try:
            with user_session(user_id) as session:
                queued += int(run_due(session, schedule_id))
        except Exception as error:
            log.error("schedule.run_failed", schedule_id=str(schedule_id), error=error)
    return queued
