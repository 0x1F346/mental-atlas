"""A photographed page as a journal entry (plan v2 section 9.3).

The owner photographs a page they wrote by hand. The image is kept beside a draft, an
`ImageReader` reads it, and the reading becomes the draft's text for the owner to check
against the image. Nothing reaches the atlas until the owner says the entry is done;
from there it is a journal source like any other, drawn from the text the owner checked.

The reader copies out the owner's own words. It is not Ljós and it adds nothing of its
own: a page it cannot read stays unread, and the owner types it instead.
"""

import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session

from atlas.db.ids import new_id
from atlas.db.models import JournalEntry, MediaFile
from atlas.journal.entries import MAX_BODY_CHARS, PAGE, JournalError
from atlas.pipeline import queue
from atlas.pipeline.prompts import load_prompt, prompt_version
from atlas.providers.base import (
    BlobStore,
    ImageReader,
    ImageReadFailed,
    ImageReadRequest,
)
from atlas.settings import Settings

READ_PAGE = queue.READ_PAGE
PROMPT, PROMPT_VERSION = "read_page", 1
WAITING, READING, READ, FAILED = "waiting", "reading", "read", "failed"
# What an image reader accepts (checked 2026-12-08).
IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/gif", "image/webp"})
# The provider's limit is 10 MB once encoded, and encoding adds a third.
MAX_PAGE_BYTES = 7_000_000
# What the prompt tells the reader to answer for a page with nothing to read.
NO_TEXT = "[no text]"
ROLE = "page"


def page_key(user_id: uuid.UUID, entry_id: uuid.UUID) -> str:
    return f"journal/{user_id}/{entry_id}/page"


def start(session: Session, user_id: uuid.UUID, *, content_type: str) -> JournalEntry:
    """A draft that waits for its image. Nothing is queued until the image has arrived."""
    if content_type not in IMAGE_TYPES:
        raise JournalError(
            "unsupported_media_type", "Use a JPEG, PNG, WebP or GIF image of the page.", 415
        )
    entry_id = new_id()
    entry = JournalEntry(
        id=entry_id,
        user_id=user_id,
        way=PAGE,
        body="",
        page_key=page_key(user_id, entry_id),
        page_mime=content_type,
        read_status=WAITING,
    )
    session.add(entry)
    session.flush()
    session.refresh(entry)
    return entry


def request_reading(session: Session, entry: JournalEntry, blobs: BlobStore) -> None:
    """The image has arrived, or a failed reading is tried again: queue the reading."""
    if entry.page_key is None:
        raise JournalError("entry_has_no_page", "This entry has no page to read.")
    if entry.source_id is not None:
        raise JournalError("entry_finished", "This entry is already in the atlas.", 409)
    if entry.read_status == READING:
        return
    if entry.read_status == READ:
        raise JournalError("page_already_read", "This page has been read.", 409)
    info = blobs.head(entry.page_key)
    if info is None:
        raise JournalError("page_missing", "The image has not arrived.", 409)
    if info.bytes > MAX_PAGE_BYTES:
        blobs.delete(entry.page_key)
        raise JournalError("page_too_large", "That image is too large to read.", 413)
    entry.read_status, entry.read_error = READING, None
    entry.updated_at = func.now()
    queue.enqueue_item(session, entry.user_id, {"action": READ_PAGE, "entry_id": str(entry.id)})
    session.flush()


def read(
    session: Session,
    entry_id: uuid.UUID,
    blobs: BlobStore,
    reader: ImageReader,
    settings: Settings,
) -> bool:
    """The worker's part: read the image and put the text in the draft.

    Returns False when there is nothing left to read (the draft was discarded, or was
    read already). Raises `ImageReadFailed` with a code; the text is never in it."""
    entry = session.get(JournalEntry, entry_id, with_for_update=True)
    if entry is None or entry.read_status != READING or entry.page_key is None:
        return False
    try:
        image = blobs.get(entry.page_key)
    except Exception as error:
        raise ImageReadFailed("page_missing") from error
    reading = reader.read(
        ImageReadRequest(
            model=settings.image_reader_model or settings.extraction_model,
            system=load_prompt(PROMPT, PROMPT_VERSION),
            image=image,
            media_type=entry.page_mime or "",
            max_tokens=settings.image_reader_max_tokens,
            purpose=READ_PAGE,
        )
    )
    text = reading.text.strip()
    if not text or text == NO_TEXT:
        raise ImageReadFailed("page_unreadable")
    text = text[:MAX_BODY_CHARS]
    entry.read_text = text
    entry.read_model = reading.model
    entry.read_prompt_version = prompt_version(PROMPT, PROMPT_VERSION)
    # What the owner typed after a failed reading is theirs and stays as it is.
    if not entry.body.strip():
        entry.body = text
    entry.read_status, entry.read_error = READ, None
    entry.updated_at = func.now()
    session.flush()
    return True


def failed(session: Session, entry_id: uuid.UUID, code: str) -> None:
    """The reading is given up: the draft says so, and the owner can try again or type."""
    entry = session.get(JournalEntry, entry_id, with_for_update=True)
    if entry is None or entry.read_status != READING:
        return
    entry.read_status, entry.read_error = FAILED, code
    entry.updated_at = func.now()
    session.flush()


def keep_with_source(session: Session, entry: JournalEntry, blobs: BlobStore) -> None:
    """The entry is done: its image now belongs to the source, and goes when it goes."""
    if entry.page_key is None or entry.source_id is None:
        return
    info = blobs.head(entry.page_key)
    if info is None:
        return
    session.add(
        MediaFile(
            user_id=entry.user_id,
            source_id=entry.source_id,
            storage_key=entry.page_key,
            mime_type=entry.page_mime or info.content_type,
            bytes=info.bytes,
            role=ROLE,
        )
    )
    session.flush()
