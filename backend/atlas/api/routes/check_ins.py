"""Check-ins: record one, and read them back (plan v2 sections 7 and 9.2).

No model is involved in either route. The numbers are written as given; a note becomes
a source of kind `check_in` and waits for the pipeline and the owner's review.
"""

import datetime
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import func, select

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.companion import conversations
from atlas.db.models import CheckIn
from atlas.logging import get_logger
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers
from atlas.signals import check_ins
from atlas.signals.check_ins import SCALE_MAX, SCALE_MIN

router = APIRouter(tags=["check-ins"])
log = get_logger("atlas.api.check_ins")

ProvidersDep = Annotated[Providers, Depends(get_providers)]
Scale = Annotated[int, Field(ge=SCALE_MIN, le=SCALE_MAX)]


class CheckInCreate(BaseModel):
    # When it was; left out, it is now.
    at: datetime.datetime | None = None
    # 1 (lowest) to 5 (highest).
    mood: Scale
    energy: Scale
    sleep_hours: Annotated[float, Field(ge=0, le=24)] | None = None
    sleep_quality: Scale | None = None
    tags: list[str] = Field(default_factory=list)
    # A few words of the owner's own. It becomes a source and goes through the pipeline.
    note: str | None = None


class CheckInOut(BaseModel):
    id: uuid.UUID
    at: datetime.datetime
    mood: int
    energy: int
    sleep_hours: float | None
    sleep_quality: int | None
    tags: list[str]
    # The source the note became, if a note was written and still exists.
    note_source_id: uuid.UUID | None


class CheckInList(BaseModel):
    # Newest first. A day without a check-in is simply absent.
    check_ins: list[CheckInOut]
    # The owner's own recent tags, to offer again.
    tags: list[str]


def _out(row: CheckIn) -> CheckInOut:
    return CheckInOut.model_validate(row, from_attributes=True)


@router.post("/check-ins", status_code=201)
def create_check_in(
    body: CheckInCreate, auth: AuthDep, db: DbDep, providers: ProvidersDep
) -> CheckInOut:
    now = db.scalar(select(func.now()))
    assert now is not None
    try:
        row = check_ins.record(
            db,
            auth.user_id,
            providers.blobs,
            now=now,
            at=body.at,
            mood=body.mood,
            energy=body.energy,
            sleep_hours=body.sleep_hours,
            sleep_quality=body.sleep_quality,
            tags=body.tags,
            note=body.note,
        )
    except check_ins.CheckInError as error:
        raise ApiError(422, error.code, error.message) from error
    if check_ins.is_low(row) and check_ins.low_now(db, now):
        # A low check-in turns Ljós quiet in a conversation that is open (section 8.6).
        # Code does this from the number the owner entered; no model is asked.
        conversations.quiet_for_low_check_in(db)
    # Never the numbers, the tags or the note: only that one was made.
    log.info("check_in.recorded", check_in_id=str(row.id), note=row.note_source_id is not None)
    return _out(row)


@router.get("/check-ins")
def list_check_ins(
    db: DbDep,
    since: AwareDatetime | None = None,
    until: AwareDatetime | None = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> CheckInList:
    rows = check_ins.listing(db, since=since, until=until, limit=limit)
    return CheckInList(check_ins=[_out(row) for row in rows], tags=check_ins.known_tags(db))
