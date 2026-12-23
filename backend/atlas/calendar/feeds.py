"""The owner's calendar feeds and what was last read from them (M23-T3).

Read-only: one GET of the address the owner gave, through the `CalendarFetcher`
interface, in the worker. Every read replaces the feed's items, so what is on the
timeline is what the calendar said last. Nothing is ever sent to a calendar, and
nothing read from one goes to a model.
"""

import datetime
import uuid
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from atlas.calendar import ics
from atlas.db.models import CalendarFeed, CalendarItem
from atlas.db.session import user_session
from atlas.pipeline import queue
from atlas.providers.base import CalendarFetcher, CalendarFetchFailed

ACTION = "fetch_calendar"
WAITING, OK, FAILED = "waiting", "ok", "failed"
MAX_FEEDS = 5
MAX_URL_CHARS = 2000
MAX_NAME_CHARS = 80
# How far around now a calendar is kept.
BACK = datetime.timedelta(days=366 * 2)
AHEAD = datetime.timedelta(days=366)


class CalendarError(Exception):
    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def clean_url(url: str) -> str:
    """The address as it is kept: https, with a host. A `webcal:` address, which is
    how calendars hand these out, is the same address over https."""
    cleaned = url.strip()
    if cleaned.lower().startswith("webcal://"):
        cleaned = "https://" + cleaned[len("webcal://") :]
    try:
        parts = urlsplit(cleaned)
        parts.port  # noqa: B018  (raises for a port that is not a number)
    except ValueError as error:
        raise CalendarError("address_invalid", "That is not a calendar address.") from error
    if (
        parts.scheme != "https"
        or not parts.hostname
        or len(cleaned) > MAX_URL_CHARS
        or any(ch.isspace() for ch in cleaned)
    ):
        raise CalendarError(
            "address_invalid", "Give the calendar's address, starting with https:// or webcal://."
        )
    # "HTTPS://Calendar.Example" is the same address as its lower case, which is how it
    # is kept: the table takes only `https://`, and one address must be one feed.
    userinfo, at, host = parts.netloc.rpartition("@")
    return urlunsplit(parts._replace(scheme="https", netloc=f"{userinfo}{at}{host.lower()}"))


def host_of(row: CalendarFeed) -> str:
    """Where a feed is read from, without the part of its address that is secret."""
    return urlsplit(row.url).hostname or ""


def get(session: Session, feed_id: uuid.UUID) -> CalendarFeed:
    row = session.get(CalendarFeed, feed_id)
    if row is None:
        raise CalendarError("feed_not_found", "No such calendar.", status=404)
    return row


def listing(session: Session) -> list[CalendarFeed]:
    return list(session.scalars(select(CalendarFeed).order_by(CalendarFeed.created_at)))


def _queue(session: Session, row: CalendarFeed) -> None:
    queue.enqueue_item(session, row.user_id, {"action": ACTION, "feed_id": str(row.id)})


def create(session: Session, user_id: uuid.UUID, *, url: str, name: str = "") -> CalendarFeed:
    cleaned = clean_url(url)
    held = listing(session)
    if len(held) >= MAX_FEEDS:
        raise CalendarError("too_many_feeds", "Remove a calendar before adding another.", 409)
    if any(row.url == cleaned for row in held):
        raise CalendarError("feed_exists", "That calendar is already here.", 409)
    row = CalendarFeed(user_id=user_id, url=cleaned, name=" ".join(name.split())[:MAX_NAME_CHARS])
    session.add(row)
    session.flush()
    _queue(session, row)
    return row


def refresh(session: Session, row: CalendarFeed) -> CalendarFeed:
    """Ask for the feed to be read again."""
    row.status, row.error = WAITING, None
    session.flush()
    _queue(session, row)
    return row


def remove(session: Session, row: CalendarFeed) -> None:
    """Remove a feed and everything read from it."""
    session.delete(row)
    session.flush()


def items(
    session: Session, since: datetime.datetime, until: datetime.datetime
) -> list[CalendarItem]:
    return list(
        session.scalars(
            select(CalendarItem)
            .where(CalendarItem.starts_at >= since, CalendarItem.starts_at < until)
            .order_by(CalendarItem.starts_at, CalendarItem.id)
        )
    )


def run(user_id: uuid.UUID, payload: dict[str, Any], fetcher: CalendarFetcher) -> None:
    """Read one feed and replace its items. Raises `CalendarFetchFailed` when the
    calendar cannot be read; what was read before then stays."""
    feed_id = uuid.UUID(str(payload["feed_id"]))
    with user_session(user_id) as session:
        row = session.get(CalendarFeed, feed_id)
        if row is None:
            return  # Removed since it was queued.
        url = row.url
    data = fetcher.fetch(url)
    now = datetime.datetime.now(datetime.UTC)
    try:
        occasions = ics.read(data, now - BACK, now + AHEAD, now)
    except ics.NotACalendar as error:
        raise CalendarFetchFailed("not_a_calendar") from error
    with user_session(user_id) as session:
        row = session.get(CalendarFeed, feed_id, with_for_update=True)
        if row is None:
            return
        session.execute(delete(CalendarItem).where(CalendarItem.feed_id == feed_id))
        session.add_all(
            CalendarItem(
                user_id=user_id,
                feed_id=feed_id,
                uid=occasion.uid,
                starts_at=occasion.starts_at,
                ends_at=occasion.ends_at,
                all_day=occasion.all_day,
                title=occasion.title,
            )
            for occasion in occasions
        )
        row.status, row.error = OK, None
        row.last_fetched_at = func.now()


def failed(session: Session, payload: dict[str, Any], code: str) -> None:
    row = session.get(CalendarFeed, uuid.UUID(str(payload["feed_id"])))
    if row is not None:
        row.status, row.error = FAILED, code
        session.flush()
