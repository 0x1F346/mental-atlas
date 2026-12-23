"""Journeys (plan v2 section 9.8): preparing for a planned intensive session, one
still screen during it, and the days after.

Every word in a journey is the owner's. Nothing here asks a model anything, gives
advice, or names a substance. The stages go one way, with two steps back the owner
may take: from ready to preparing, and from closed to integrating.

A journey cannot be made ready with no sitter recorded unless the owner says, in so
many words, that they go ahead without one. That is kept with its time.
"""

import datetime
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import Journey, JourneyEntry, Source
from atlas.domain.generated.vocabulary import SourceKind, SourceStatus
from atlas.journeys.errors import JourneyError
from atlas.pipeline import sources
from atlas.pipeline.sources import DuplicateSource
from atlas.practices.errors import PracticeError
from atlas.practices.library import clean_url
from atlas.providers.base import BlobStore

PREPARING, READY, IN_SESSION, INTEGRATING, CLOSED = (
    "preparing", "ready", "in_session", "integrating", "closed",
)  # fmt: skip
STAGES = (PREPARING, READY, IN_SESSION, INTEGRATING, CLOSED)
MOVES: dict[str, frozenset[str]] = {
    PREPARING: frozenset({READY}),
    READY: frozenset({PREPARING, IN_SESSION}),
    IN_SESSION: frozenset({INTEGRATING}),
    INTEGRATING: frozenset({CLOSED}),
    CLOSED: frozenset({INTEGRATING}),
}
PREPARATION, SESSION, INTEGRATION = "preparation", "session", "integration"

MAX_TITLE_CHARS = 120
MAX_LINE_CHARS = 300
MAX_TEXT_CHARS = 4000
MAX_NOTE_CHARS = 20_000
MAX_CHECKLIST = 30
NOTE_TITLE = "Journey note"
VOICE_TITLE = "Journey voice note"
# The standing item (plan v2 section 9.8). It cannot be removed or reworded.
STANDING_ID = "clinicians"
STANDING_TEXT = (
    "I have talked this plan, and what I currently take, through with my therapist "
    "and with my prescriber."
)
# What the owner may change, by stage. In session nothing changes.
_PREPARED = frozenset({
    "title", "planned_for", "intention", "setting", "sitter_name", "sitter_contact",
    "checklist", "grounding_notes", "playlist_url", "follow_up",
})  # fmt: skip
EDITABLE: dict[str, frozenset[str]] = {
    PREPARING: _PREPARED,
    READY: _PREPARED,
    IN_SESSION: frozenset(),
    INTEGRATING: frozenset({"title", "follow_up"}),
    CLOSED: frozenset({"title"}),
}


def _now(session: Session) -> datetime.datetime:
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return now


def _line(value: str, limit: int, code: str) -> str:
    cleaned = " ".join(value.split())
    if len(cleaned) > limit:
        raise JourneyError(code, "That is too long.")
    return cleaned


def _text(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) > MAX_TEXT_CHARS:
        raise JourneyError("text_too_long", "That is too long.")
    return cleaned


def _title(value: str) -> str:
    cleaned = _line(value, MAX_TITLE_CHARS, "title_too_long")
    if not cleaned:
        raise JourneyError("title_empty", "Give it a name.")
    return cleaned


def _playlist(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    try:
        return clean_url(value)
    except PracticeError as error:
        raise JourneyError(error.code, error.message) from error


def checklist_of(items: list[dict[str, Any]] | None, before: list[Any] | None = None) -> list[Any]:
    """A checklist with the standing item first and as it is worded here. Whether it
    is done is the owner's to say."""
    was_done = any(
        isinstance(item, dict) and item.get("id") == STANDING_ID and item.get("done") is True
        for item in before or []
    )
    standing = {"id": STANDING_ID, "text": STANDING_TEXT, "done": was_done}
    rest: list[dict[str, Any]] = []
    for item in items or []:
        if item.get("id") == STANDING_ID:
            standing["done"] = item.get("done") is True
            continue
        text = _line(str(item.get("text") or ""), MAX_LINE_CHARS, "item_too_long")
        if not text:
            continue
        item_id = str(item.get("id") or "")[:64] or uuid.uuid4().hex
        rest.append({"id": item_id, "text": text, "done": item.get("done") is True})
    if len(rest) + 1 > MAX_CHECKLIST:
        raise JourneyError("checklist_too_long", "That is too many items for one list.")
    if len({item["id"] for item in rest}) != len(rest):
        raise JourneyError("checklist_invalid", "Two items share an id.")
    return [standing, *rest]


def has_sitter(row: Journey) -> bool:
    return bool(row.sitter_name.strip() and row.sitter_contact.strip())


def get(session: Session, journey_id: uuid.UUID) -> Journey:
    row = session.get(Journey, journey_id)
    if row is None:
        raise JourneyError("journey_not_found", "No such journey.", status=404)
    return row


def listing(session: Session) -> list[Journey]:
    """Every journey, newest first."""
    return list(session.scalars(select(Journey).order_by(Journey.created_at.desc(), Journey.id)))


def in_session(session: Session) -> Journey | None:
    """The journey that is in session now, if one is."""
    return session.scalars(select(Journey).where(Journey.stage == IN_SESSION)).first()


def create(
    session: Session,
    user_id: uuid.UUID,
    *,
    title: str,
    planned_for: datetime.datetime | None = None,
) -> Journey:
    row = Journey(
        user_id=user_id,
        title=_title(title),
        planned_for=planned_for,
        stage=PREPARING,
        checklist=checklist_of(None),
    )
    session.add(row)
    session.flush()
    return row


def edit(session: Session, row: Journey, fields: dict[str, Any]) -> Journey:
    """Change what the owner wrote. `fields` holds only what was sent."""
    refused = set(fields) - EDITABLE[row.stage]
    if refused:
        if row.stage == IN_SESSION:
            raise JourneyError("in_session_fixed", "Nothing changes while in session.", 409)
        raise JourneyError("stage_fixed", "That can no longer be changed.", 409)
    if "title" in fields:
        row.title = _title(fields["title"] or "")
    if "planned_for" in fields:
        row.planned_for = fields["planned_for"]
    if "intention" in fields:
        row.intention = _text(fields["intention"] or "")
    if "setting" in fields:
        row.setting = _text(fields["setting"] or "")
    if "grounding_notes" in fields:
        row.grounding_notes = _text(fields["grounding_notes"] or "")
    if "sitter_name" in fields:
        row.sitter_name = _line(fields["sitter_name"] or "", MAX_LINE_CHARS, "sitter_too_long")
    if "sitter_contact" in fields:
        row.sitter_contact = _line(
            fields["sitter_contact"] or "", MAX_LINE_CHARS, "sitter_too_long"
        )
    if "playlist_url" in fields:
        row.playlist_url = _playlist(fields["playlist_url"])
    if "checklist" in fields:
        row.checklist = checklist_of(fields["checklist"], row.checklist)
    if "follow_up" in fields:
        row.follow_up = fields["follow_up"] is True
    if row.stage == READY and not has_sitter(row) and row.sitter_override_at is None:
        raise JourneyError(
            "sitter_required", "A journey that is ready needs its sitter. Step back first.", 409
        )
    row.updated_at = func.now()
    session.flush()
    return row


def move(session: Session, row: Journey, stage: str, *, without_sitter: bool = False) -> Journey:
    """Take a journey to its next stage, or one of the two steps back."""
    if stage == row.stage:
        return row
    if stage not in MOVES[row.stage]:
        raise JourneyError("stage_not_next", "A journey cannot go there from here.", 409)
    now = _now(session)
    if stage == READY:
        if without_sitter:
            row.sitter_override_at = now
        elif not has_sitter(row) and row.sitter_override_at is None:
            raise JourneyError(
                "sitter_required",
                "Record who sits with you and how to reach them, or say that you go "
                "ahead without a sitter.",
                409,
            )
    if stage == PREPARING:
        # Going ahead without a sitter is said each time the journey is made ready: a
        # step back takes the earlier word with it.
        row.sitter_override_at = None
    if stage == IN_SESSION:
        if in_session(session) is not None:
            raise JourneyError("another_in_session", "Another journey is in session.", 409)
        row.started_at = now
    if stage == INTEGRATING and row.stage == IN_SESSION:
        assert row.started_at is not None
        row.ended_at = max(now, row.started_at)
    row.stage = stage
    row.updated_at = func.now()
    session.flush()
    return row


def remove(session: Session, row: Journey) -> None:
    """Remove a journey. What was written around it stays: each is a source of its
    own, removed like any other."""
    if row.stage == IN_SESSION:
        raise JourneyError("in_session_fixed", "End the session first.", 409)
    session.delete(row)
    session.flush()


# --- Entries ---------------------------------------------------------------------


# Kept on the source itself, so it still says where it came from after the journey's
# own record is removed. A curated export leaves such sources out (plan v2 section 9.8).
MARK = "journey"


def mark(source: Source) -> None:
    source.metadata_ = {**(source.metadata_ or {}), MARK: True}


def is_marked(metadata: dict[str, Any] | None) -> bool:
    return bool(metadata) and (metadata or {}).get(MARK) is True


def entries(session: Session, row: Journey) -> list[tuple[JourneyEntry, Source]]:
    """What was written or recorded around a journey, oldest first. An entry whose
    source the owner deleted is not listed."""
    found = session.execute(
        select(JourneyEntry, Source)
        .join(Source, Source.id == JourneyEntry.source_id)
        .where(JourneyEntry.journey_id == row.id)
        .order_by(JourneyEntry.created_at, JourneyEntry.id)
    ).all()
    return [(entry, source) for entry, source in found]


def get_entry(session: Session, row: Journey, entry_id: uuid.UUID) -> JourneyEntry:
    entry = session.get(JourneyEntry, entry_id)
    if entry is None or entry.journey_id != row.id:
        raise JourneyError("entry_not_found", "No such entry.", status=404)
    return entry


def add_note(session: Session, row: Journey, blobs: BlobStore, text: str) -> JourneyEntry:
    """A note of the owner's own, before or after. It becomes a source of kind `note`
    and goes through the pipeline. None can be written in session."""
    if row.stage == IN_SESSION:
        raise JourneyError("in_session_fixed", "Nothing is written while in session.", 409)
    if row.stage == CLOSED:
        raise JourneyError("stage_fixed", "This journey is closed.", 409)
    cleaned = text.strip()
    if not cleaned:
        raise JourneyError("note_empty", "Write something first.")
    if len(cleaned) > MAX_NOTE_CHARS:
        raise JourneyError("note_too_long", "That note is too long.")
    source = sources.create_text_source(
        session,
        row.user_id,
        blobs,
        kind=SourceKind.NOTE,
        title=NOTE_TITLE,
        occurred_at=_now(session),
        text=cleaned,
        unique=False,
    )
    mark(source)
    entry = JourneyEntry(
        user_id=row.user_id,
        journey_id=row.id,
        phase=INTEGRATION if row.stage == INTEGRATING else PREPARATION,
        source_id=source.id,
    )
    session.add(entry)
    session.flush()
    return entry


def start_voice_note(session: Session, row: Journey, mime_type: str) -> tuple[JourneyEntry, str]:
    """A place to send a recording made in session. The source is made and nothing is
    queued: it is not processed until the session is over (`release`). Returns the
    entry and the storage key to upload to."""
    if row.stage != IN_SESSION:
        raise JourneyError("not_in_session", "A voice note is recorded in session.", 409)
    source, media = sources.create_source(
        session,
        row.user_id,
        kind=SourceKind.VOICE_NOTE,
        title=VOICE_TITLE,
        occurred_at=_now(session),
        expected_names=[],
        mime_type=mime_type,
    )
    mark(source)
    entry = JourneyEntry(user_id=row.user_id, journey_id=row.id, phase=SESSION, source_id=source.id)
    session.add(entry)
    session.flush()
    return entry, media.storage_key


def held(session: Session, source_id: uuid.UUID) -> bool:
    """Whether a source is a recording of a journey still in session, and so must not
    be processed yet."""
    return (
        session.scalar(
            select(JourneyEntry.id)
            .join(Journey, Journey.id == JourneyEntry.journey_id)
            .where(JourneyEntry.source_id == source_id, Journey.stage == IN_SESSION)
        )
        is not None
    )


def release(session: Session, row: Journey, blobs: BlobStore, workdir: Path) -> list[str]:
    """After the session: queue what was recorded in it. A recording that never
    arrived, or that repeats an earlier file, is dropped. Returns storage keys to
    delete."""
    keys: list[str] = []
    for index, (entry, source) in enumerate(entries(session, row)):
        if entry.phase != SESSION or source.status != SourceStatus.UPLOADED.value:
            continue
        place = workdir / f"held-{index}"
        place.mkdir()
        try:
            sources.complete_upload(session, source, blobs, place)
        except (FileNotFoundError, DuplicateSource):
            keys.extend(sources.retract(session, source.id))
    session.flush()
    return keys


def flag(session: Session, entry: JourneyEntry, for_therapy: bool) -> JourneyEntry:
    """The owner's mark on an entry: bring this to therapy."""
    entry.for_therapy = for_therapy
    session.flush()
    return entry
