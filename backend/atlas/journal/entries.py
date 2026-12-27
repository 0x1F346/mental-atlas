"""Journal entries: start one, save it as it is written, and send it to the atlas.

A draft is only the owner's text, kept so that nothing is lost between keystrokes. No
model reads it and nothing of it is in the atlas. When the owner says it is done, the
text becomes a source of kind `journal` and goes through the pipeline and the review
window like any other source. After that the entry cannot be changed: what the atlas
holds was drawn from exactly that text.
"""

import datetime
import uuid

from sqlalchemy import ColumnElement, and_, delete, func, not_, select
from sqlalchemy.orm import Session

from atlas.db.models import JournalEntry, Source
from atlas.domain.generated.vocabulary import SourceKind
from atlas.journal.prompt import Prompt
from atlas.pipeline import sources
from atlas.providers.base import BlobStore

WRITTEN, GUIDED, SPOKEN, PAGE, FILE = "written", "guided", "spoken", "page", "file"
MAX_BODY_CHARS = 200_000
MAX_TITLE_CHARS = 200
# The source's title when the owner gave the entry none.
DEFAULT_TITLE = "Journal entry"
EXCERPT_CHARS = 160


class JournalError(Exception):
    """Something the journal cannot do. Carries a code and a message, no content."""

    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(code)
        self.code, self.message, self.status = code, message, status


# How long an empty draft may stand open in a tab before a new entry clears it away.
EMPTY_KEPT = datetime.timedelta(days=1)


def _empty() -> ColumnElement[bool]:
    """A draft of the owner's own writing that has nothing in it."""
    return and_(
        JournalEntry.source_id.is_(None),
        JournalEntry.page_key.is_(None),
        func.btrim(JournalEntry.body, " \t\r\n") == "",
        func.coalesce(JournalEntry.title, "") == "",
    )


def clear_empty(session: Session) -> None:
    """Drafts left with nothing in them, as by a tab that was closed, are not kept."""
    session.execute(
        delete(JournalEntry).where(_empty(), JournalEntry.updated_at < func.now() - EMPTY_KEPT)
    )


def _checked_time(at: datetime.datetime) -> datetime.datetime:
    if at.tzinfo is None:
        raise JournalError("date_needs_zone", "Give the date with its time zone.")
    return at


def _checked_body(body: str) -> str:
    if len(body) > MAX_BODY_CHARS:
        raise JournalError("entry_too_long", "That is too long for one journal entry.")
    return body


def start(
    session: Session,
    user_id: uuid.UUID,
    *,
    way: str = WRITTEN,
    body: str = "",
    title: str | None = None,
    occurred_at: datetime.datetime | None = None,
    prompt: Prompt | None = None,
) -> JournalEntry:
    """A new draft. Nothing is queued and no provider is asked. A prompt is kept beside
    the draft, apart from its text."""
    clear_empty(session)
    entry = JournalEntry(user_id=user_id, way=way, body=_checked_body(body))
    if prompt is not None:
        entry.prompt, entry.prompt_version = prompt.text, prompt.version
    if title is not None:
        entry.title = title.strip() or None
    if occurred_at is not None:
        entry.occurred_at = _checked_time(occurred_at)
    session.add(entry)
    session.flush()
    session.refresh(entry)
    return entry


# The kinds of source an entry may point at from the start, by how it came in.
ATTACHABLE: dict[str, frozenset[str]] = {
    SPOKEN: frozenset({SourceKind.VOICE_NOTE.value}),
    # A recording added as a file. A text file comes in as a draft instead.
    FILE: frozenset({SourceKind.VOICE_NOTE.value}),
}


def attach(session: Session, user_id: uuid.UUID, *, way: str, source: Source) -> JournalEntry:
    """An entry for something that is already a source: a recording made in the browser
    goes through the voice note path, and the journal only keeps its place in the list."""
    if source.kind not in ATTACHABLE.get(way, frozenset()):
        raise JournalError("source_not_a_journal_entry", "That source is not a journal entry.")
    taken = session.scalar(select(JournalEntry.id).where(JournalEntry.source_id == source.id))
    if taken is not None:
        raise JournalError("entry_exists", "That source is already in the journal.", 409)
    entry = JournalEntry(
        user_id=user_id,
        way=way,
        source_id=source.id,
        occurred_at=source.occurred_at,
        finished_at=func.now(),
    )
    session.add(entry)
    session.flush()
    session.refresh(entry)
    return entry


def save(
    session: Session,
    entry: JournalEntry,
    *,
    body: str | None = None,
    title: str | None = None,
    occurred_at: datetime.datetime | None = None,
) -> JournalEntry:
    """Keep the draft as it now stands. Left-out fields stay as they were."""
    if entry.finished_at is not None or entry.source_id is not None:
        raise JournalError("entry_finished", "This entry is already in the atlas.", 409)
    if body is not None:
        entry.body = _checked_body(body)
    if title is not None:
        entry.title = title.strip() or None
    if occurred_at is not None:
        entry.occurred_at = _checked_time(occurred_at)
    entry.updated_at = func.now()
    session.flush()
    session.refresh(entry)
    return entry


def finish(session: Session, entry: JournalEntry, blobs: BlobStore) -> Source:
    """The owner is done: the text becomes a `journal` source and is queued."""
    if entry.finished_at is not None or entry.source_id is not None:
        raise JournalError("entry_finished", "This entry is already in the atlas.", 409)
    if entry.read_status == "reading":
        raise JournalError("page_being_read", "The page is still being read.", 409)
    text = entry.body.strip()
    if not text:
        raise JournalError("entry_empty", "There is nothing written yet.")
    source = sources.create_text_source(
        session,
        entry.user_id,
        blobs,
        kind=SourceKind.JOURNAL,
        title=entry.title or DEFAULT_TITLE,
        occurred_at=entry.occurred_at,
        text=text,
        # Two entries may hold the same few words; they are still two entries.
        unique=False,
    )
    entry.source_id = source.id
    entry.finished_at = func.now()
    entry.updated_at = func.now()
    session.flush()
    session.refresh(entry)
    return source


def discard(session: Session, entry: JournalEntry) -> str | None:
    """Throw a draft away. An entry that is in the atlas goes only with its source.
    Returns the storage key of the draft's page image, for the caller to delete."""
    if entry.source_id is not None:
        raise JournalError(
            "entry_finished", "This entry is in the atlas. Delete its source instead.", 409
        )
    key = entry.page_key
    session.delete(entry)
    session.flush()
    return key


def listing(session: Session, limit: int = 200) -> list[tuple[JournalEntry, Source | None]]:
    """Entries with their sources, newest first by the day they are about. A draft with
    nothing in it is not one of them (D-174)."""
    rows = session.execute(
        select(JournalEntry, Source)
        .outerjoin(Source, Source.id == JournalEntry.source_id)
        .where(not_(_empty()))
        .order_by(JournalEntry.occurred_at.desc(), JournalEntry.id.desc())
        .limit(limit)
    )
    return [(entry, source) for entry, source in rows]


def excerpt(body: str) -> str:
    """The opening words of an entry, for the list."""
    words = " ".join(body.split())
    return words if len(words) <= EXCERPT_CHARS else words[: EXCERPT_CHARS - 1].rstrip() + "…"
