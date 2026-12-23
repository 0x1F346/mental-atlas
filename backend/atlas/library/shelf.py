"""The library (plan v2 section 9.10): what the owner reads, listens to or watches,
with a state and a reason of their own, and passages they marked.

A highlight's `text` is the author's words. It is kept in its own table and goes
nowhere else: not to the pipeline, not to a model, not to Ljós (rule 13). What the
owner writes about a highlight is theirs: it becomes a source of kind `note` and goes
through the pipeline like any other.
"""

import datetime
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import Highlight, LibraryItem
from atlas.domain.generated.vocabulary import SourceKind
from atlas.library.errors import LibraryError
from atlas.library.limits import KINDS, MAX_CREATOR_CHARS, MAX_TITLE_CHARS
from atlas.pipeline import sources
from atlas.providers.base import BlobStore

__all__ = ["KINDS", "MAX_CREATOR_CHARS", "MAX_TITLE_CHARS"]

WANT, READING, FINISHED, SET_ASIDE = "want", "reading", "finished", "set_aside"
STATES = (WANT, READING, FINISHED, SET_ASIDE)

MAX_WHY_CHARS = 2000
MAX_HIGHLIGHT_CHARS = 5000
MAX_LOCATION_CHARS = 80
MAX_NOTE_CHARS = 20_000
MAX_HIGHLIGHTS = 500
NOTE_TITLE = "Library note"


def now(session: Session) -> datetime.datetime:
    at: datetime.datetime | None = session.scalar(select(func.now()))
    assert at is not None
    return at


def _line(value: str, limit: int, code: str) -> str:
    cleaned = " ".join(value.split())
    if len(cleaned) > limit:
        raise LibraryError(code, "That is too long.")
    return cleaned


def _title(value: str) -> str:
    cleaned = _line(value, MAX_TITLE_CHARS, "title_too_long")
    if not cleaned:
        raise LibraryError("title_empty", "Give its title.")
    return cleaned


def _why(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) > MAX_WHY_CHARS:
        raise LibraryError("why_too_long", "That is too long.")
    return cleaned


def _check(row: LibraryItem) -> None:
    if row.started_on and row.finished_on and row.finished_on < row.started_on:
        raise LibraryError("dates_backwards", "It was finished before it was started.")


def get(session: Session, item_id: uuid.UUID) -> LibraryItem:
    row = session.get(LibraryItem, item_id)
    if row is None:
        raise LibraryError("item_not_found", "No such item.", status=404)
    return row


def listing(session: Session) -> list[LibraryItem]:
    """Every item, the newest first."""
    return list(
        session.scalars(select(LibraryItem).order_by(LibraryItem.created_at.desc(), LibraryItem.id))
    )


def create(
    session: Session,
    user_id: uuid.UUID,
    *,
    kind: str,
    title: str,
    creator: str = "",
    state: str = WANT,
    why: str = "",
) -> LibraryItem:
    row = LibraryItem(
        user_id=user_id,
        kind=kind,
        title=_title(title),
        creator=_line(creator, MAX_CREATOR_CHARS, "creator_too_long"),
        state=state,
        why=_why(why),
    )
    _dated(session, row, None)
    session.add(row)
    session.flush()
    return row


def _dated(session: Session, row: LibraryItem, before: str | None) -> None:
    """A state the owner sets carries its day, unless they gave one: begun today,
    finished today. The owner can change either."""
    today = now(session).astimezone(datetime.UTC).date()
    if row.state == READING and before != READING and row.started_on is None:
        row.started_on = today
    if row.state == FINISHED and before != FINISHED and row.finished_on is None:
        row.finished_on = max(today, row.started_on) if row.started_on else today


def edit(session: Session, row: LibraryItem, fields: dict[str, Any]) -> LibraryItem:
    """Change what the owner wrote. `fields` holds only what was sent."""
    before = row.state
    if "kind" in fields and fields["kind"] is not None:
        row.kind = fields["kind"]
    if "title" in fields:
        row.title = _title(fields["title"] or "")
    if "creator" in fields:
        row.creator = _line(fields["creator"] or "", MAX_CREATOR_CHARS, "creator_too_long")
    if "why" in fields:
        row.why = _why(fields["why"] or "")
    if "started_on" in fields:
        row.started_on = fields["started_on"]
    if "finished_on" in fields:
        row.finished_on = fields["finished_on"]
    if "state" in fields and fields["state"] is not None:
        row.state = fields["state"]
        _dated(session, row, before)
    _check(row)
    row.updated_at = func.now()
    session.flush()
    return row


def remove(session: Session, row: LibraryItem) -> None:
    """Remove an item and its highlights. A note the owner wrote on one stays: it is
    a source of its own."""
    session.delete(row)
    session.flush()


# --- Highlights ------------------------------------------------------------------


def highlights(session: Session, row: LibraryItem) -> list[Highlight]:
    """The passages marked in an item, in the order they were added."""
    return list(
        session.scalars(
            select(Highlight)
            .where(Highlight.library_item_id == row.id)
            .order_by(Highlight.created_at, Highlight.id)
        )
    )


def counts(session: Session) -> dict[uuid.UUID, int]:
    found = session.execute(
        select(Highlight.library_item_id, func.count()).group_by(Highlight.library_item_id)
    ).all()
    return {item_id: number for item_id, number in found}


def get_highlight(session: Session, row: LibraryItem, highlight_id: uuid.UUID) -> Highlight:
    found = session.get(Highlight, highlight_id)
    if found is None or found.library_item_id != row.id:
        raise LibraryError("highlight_not_found", "No such highlight.", status=404)
    return found


def _note(session: Session, highlight: Highlight, blobs: BlobStore, note: str) -> None:
    """The owner's own words about a passage. Only these are made a source: the
    passage itself is never put in it."""
    text = note.strip()
    if not text:
        return
    if highlight.note_source_id is not None:
        raise LibraryError("note_exists", "This highlight already has its note.", 409)
    if len(text) > MAX_NOTE_CHARS:
        raise LibraryError("note_too_long", "That note is too long.")
    source = sources.create_text_source(
        session,
        highlight.user_id,
        blobs,
        kind=SourceKind.NOTE,
        title=NOTE_TITLE,
        occurred_at=now(session),
        text=text,
        # Two highlights may be met with the same few words.
        unique=False,
    )
    highlight.note_source_id = source.id


def add_highlight(
    session: Session,
    row: LibraryItem,
    blobs: BlobStore,
    *,
    text: str,
    location: str = "",
    note: str = "",
) -> Highlight:
    """Keep a passage as the author wrote it, with the owner's note if they gave one."""
    passage = text.strip()
    if not passage:
        raise LibraryError("highlight_empty", "Paste or type the passage first.")
    if len(passage) > MAX_HIGHLIGHT_CHARS:
        raise LibraryError("highlight_too_long", "That passage is too long.")
    if len(highlights(session, row)) >= MAX_HIGHLIGHTS:
        raise LibraryError("too_many_highlights", "That is too many highlights for one item.", 409)
    found = Highlight(
        user_id=row.user_id,
        library_item_id=row.id,
        text=passage,
        location=_line(location, MAX_LOCATION_CHARS, "location_too_long"),
    )
    session.add(found)
    session.flush()
    _note(session, found, blobs, note)
    session.flush()
    return found


def note_highlight(session: Session, highlight: Highlight, blobs: BlobStore, note: str) -> None:
    """Add the owner's note to a highlight that has none. It is written once."""
    if not note.strip():
        raise LibraryError("note_empty", "Write something first.")
    _note(session, highlight, blobs, note)
    session.flush()


def remove_highlight(session: Session, highlight: Highlight) -> None:
    """Remove a passage. The note written on it, a source of its own, stays."""
    session.delete(highlight)
    session.flush()
