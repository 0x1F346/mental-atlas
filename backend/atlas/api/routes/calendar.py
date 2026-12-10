"""The owner's own calendar, read-only (plan v2 section 9.11, D-040): the addresses
they gave, and asking for one to be read again. What was read is on `GET /timeline`."""

import datetime
import uuid

from fastapi import APIRouter
from pydantic import BaseModel, Field

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.calendar import feeds
from atlas.calendar.feeds import CalendarError
from atlas.db.models import CalendarFeed
from atlas.logging import get_logger

router = APIRouter(tags=["calendar"])
log = get_logger("atlas.api.calendar")


def _refused(error: CalendarError) -> ApiError:
    return ApiError(error.status, error.code, error.message)


class FeedCreate(BaseModel):
    # The calendar's own address for reading it (https or webcal). A secret of the owner's.
    url: str = Field(max_length=feeds.MAX_URL_CHARS)
    name: str = Field(default="", max_length=feeds.MAX_NAME_CHARS)


class FeedOut(BaseModel):
    id: uuid.UUID
    name: str
    # Where it is read from. The rest of the address is never sent back.
    host: str
    status: str
    # A fixed code for why it could not be read; never anything from the calendar.
    error: str | None
    last_fetched_at: datetime.datetime | None


class FeedList(BaseModel):
    feeds: list[FeedOut]


def _out(row: CalendarFeed) -> FeedOut:
    return FeedOut(
        id=row.id,
        name=row.name,
        host=feeds.host_of(row),
        status=row.status,
        error=row.error,
        last_fetched_at=row.last_fetched_at,
    )


@router.get("/calendar-feeds")
def list_feeds(db: DbDep) -> FeedList:
    return FeedList(feeds=[_out(row) for row in feeds.listing(db)])


@router.post("/calendar-feeds", status_code=201)
def create_feed(body: FeedCreate, auth: AuthDep, db: DbDep) -> FeedOut:
    """Keep a calendar's address and queue its first read."""
    try:
        row = feeds.create(db, auth.user_id, url=body.url, name=body.name)
    except CalendarError as error:
        raise _refused(error) from error
    db.refresh(row)
    log.info("calendar.feed_created", feed_id=str(row.id))
    return _out(row)


@router.post("/calendar-feeds/{feed_id}/refresh", status_code=202)
def refresh_feed(feed_id: uuid.UUID, db: DbDep) -> FeedOut:
    try:
        row = feeds.refresh(db, feeds.get(db, feed_id))
    except CalendarError as error:
        raise _refused(error) from error
    return _out(row)


@router.delete("/calendar-feeds/{feed_id}", status_code=204)
def delete_feed(feed_id: uuid.UUID, db: DbDep) -> None:
    """Remove a calendar and everything read from it."""
    try:
        feeds.remove(db, feeds.get(db, feed_id))
    except CalendarError as error:
        raise _refused(error) from error
    log.info("calendar.feed_removed")
