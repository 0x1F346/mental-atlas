"""Check-ins (plan v2 section 9.2): mood, energy, sleep, tags and an optional note.

The numbers and tags are a signal: stored exactly as the owner gave them, by the API,
with no model anywhere near (rule 15). The note is the owner's own words, so it becomes
a small source of kind `check_in` and goes through the pipeline and the review window
like a journal entry. Nothing here reads a series or draws a conclusion from one.
"""

import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import CheckIn
from atlas.domain.generated.vocabulary import SourceKind
from atlas.pipeline import sources
from atlas.providers.base import BlobStore

# Mood, energy and sleep quality: 1 (lowest) to 5 (highest).
SCALE_MIN, SCALE_MAX = 1, 5
MAX_TAGS = 8
MAX_TAG_CHARS = 40
MAX_NOTE_CHARS = 4000
NOTE_TITLE = "Check-in note"
# How far ahead of the server's clock a check-in's time may be, for a device's clock.
CLOCK_SLACK = datetime.timedelta(minutes=5)
# How many of the latest check-ins the owner's own tags are gathered from.
TAG_MEMORY = 60
# A low check-in (plan v2 section 8.6): mood at or under this, by the owner's word on
# 2026-12-08 (D-098). Energy alone never makes one.
LOW_MOOD = 2
# How long the latest check-in speaks for how the owner is now.
LOW_HOLDS = datetime.timedelta(hours=12)


class CheckInError(Exception):
    """A check-in that cannot be stored. Carries a code and a message, no content."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(code)
        self.code, self.message = code, message


def clean_tags(tags: list[str]) -> list[str]:
    """The tags as typed, trimmed, without blanks or repeats."""
    cleaned = list(dict.fromkeys(" ".join(tag.split()) for tag in tags))
    cleaned = [tag for tag in cleaned if tag]
    if len(cleaned) > MAX_TAGS:
        raise CheckInError("too_many_tags", f"A check-in takes at most {MAX_TAGS} tags.")
    if any(len(tag) > MAX_TAG_CHARS for tag in cleaned):
        raise CheckInError("tag_too_long", f"A tag is at most {MAX_TAG_CHARS} characters.")
    return cleaned


def record(
    session: Session,
    user_id: uuid.UUID,
    blobs: BlobStore,
    *,
    now: datetime.datetime,
    at: datetime.datetime | None,
    mood: int,
    energy: int,
    sleep_hours: float | None = None,
    sleep_quality: int | None = None,
    tags: list[str] | None = None,
    note: str | None = None,
) -> CheckIn:
    """Store one check-in. A note, if there is one, becomes its own source and is
    queued for the pipeline; the check-in keeps only a pointer to it."""
    if at is None:
        at = now
    elif at.tzinfo is None:
        raise CheckInError("time_needs_zone", "Give the time with its time zone.")
    elif at > now + CLOCK_SLACK:
        raise CheckInError("time_in_future", "A check-in cannot be in the future.")
    row = CheckIn(
        user_id=user_id,
        at=at,
        mood=mood,
        energy=energy,
        sleep_hours=sleep_hours,
        sleep_quality=sleep_quality,
        tags=clean_tags(tags or []),
    )
    text = (note or "").strip()
    if len(text) > MAX_NOTE_CHARS:
        raise CheckInError("note_too_long", "That note is too long for a check-in.")
    if text:
        source = sources.create_text_source(
            session,
            user_id,
            blobs,
            kind=SourceKind.CHECK_IN,
            title=NOTE_TITLE,
            occurred_at=at,
            text=text,
            # Two check-ins may carry the same few words.
            unique=False,
        )
        row.note_source_id = source.id
    session.add(row)
    session.flush()
    return row


def listing(
    session: Session,
    *,
    since: datetime.datetime | None = None,
    until: datetime.datetime | None = None,
    limit: int = 200,
) -> list[CheckIn]:
    """Check-ins, newest first. A day without one is simply not in the list."""
    query = select(CheckIn).order_by(CheckIn.at.desc(), CheckIn.id.desc()).limit(limit)
    if since is not None:
        query = query.where(CheckIn.at >= since)
    if until is not None:
        query = query.where(CheckIn.at < until)
    return list(session.scalars(query))


def known_tags(session: Session) -> list[str]:
    """The owner's own recent tags, latest first, to offer again."""
    rows = session.scalars(
        select(CheckIn.tags).order_by(CheckIn.at.desc(), CheckIn.id.desc()).limit(TAG_MEMORY)
    )
    return list(dict.fromkeys(tag for tags in rows for tag in tags))


def is_low(row: CheckIn) -> bool:
    return row.mood <= LOW_MOOD


def low_now(session: Session, now: datetime.datetime) -> bool:
    """Whether the owner's latest check-in is a low one and still recent. A later
    check-in that is not low ends it. Read from the row as entered; nothing is inferred."""
    latest = session.scalars(
        select(CheckIn).order_by(CheckIn.at.desc(), CheckIn.id.desc()).limit(1)
    ).first()
    return latest is not None and is_low(latest) and now - latest.at < LOW_HOLDS
