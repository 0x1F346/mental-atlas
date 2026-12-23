"""The owner's schedules (plan v2 section 5; M28-T1): which jobs the worker runs at
set times, and whether each is on. Nothing scheduled sends anything anywhere."""

import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, model_validator

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.db.models import Schedule
from atlas.logging import get_logger
from atlas.schedule import scheduler

router = APIRouter(tags=["schedules"])
log = get_logger("atlas.api.schedules")

JobKind = Literal["weekly_review", "monthly_review", "backup"]


class ScheduleOut(BaseModel):
    job_kind: JobKind
    # A five-field cron line, in UTC.
    cron: str
    enabled: bool
    # When it is next due. A schedule that is off is not run then.
    next_run_at: datetime.datetime
    last_run_at: datetime.datetime | None


class ScheduleList(BaseModel):
    schedules: list[ScheduleOut]


class ScheduleEdit(BaseModel):
    enabled: bool | None = None
    cron: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def something(self) -> "ScheduleEdit":
        if self.enabled is None and self.cron is None:
            raise ValueError("give something to change")
        return self


def _out(row: Schedule) -> ScheduleOut:
    return ScheduleOut(
        job_kind=row.job_kind,
        cron=row.cron,
        enabled=row.enabled,
        next_run_at=row.next_run_at,
        last_run_at=row.last_run_at,
    )


@router.get("/schedules")
def list_schedules(auth: AuthDep, db: DbDep) -> ScheduleList:
    """The owner's schedules. They are made the first time they are read."""
    scheduler.ensure(db, auth.user_id)
    return ScheduleList(schedules=[_out(row) for row in scheduler.listing(db)])


@router.patch("/schedules/{job_kind}")
def edit_schedule(job_kind: JobKind, body: ScheduleEdit, auth: AuthDep, db: DbDep) -> ScheduleOut:
    scheduler.ensure(db, auth.user_id)
    try:
        row = scheduler.change(
            db, scheduler.get(db, job_kind), enabled=body.enabled, line=body.cron
        )
    except scheduler.ScheduleError as error:
        raise ApiError(error.status, error.code, error.message) from error
    log.info("schedules.changed", job_kind=job_kind, enabled=row.enabled)
    return _out(row)
