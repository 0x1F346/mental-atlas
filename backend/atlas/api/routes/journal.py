"""The journal: drafts that save as they are written, and their way into the atlas
(plan v2 section 9.3).

No model is involved in any route here. A draft is the owner's text and nothing else;
"done" makes it a source of kind `journal`, which then waits for the pipeline and the
owner's review like every other source.
"""

import datetime
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.db.models import JournalEntry, Source
from atlas.domain.generated.vocabulary import SourceKind, SourceStatus
from atlas.journal import entries, prompt
from atlas.journal.entries import MAX_TITLE_CHARS, JournalError
from atlas.logging import get_logger
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers

router = APIRouter(tags=["journal"])
log = get_logger("atlas.api.journal")

ProvidersDep = Annotated[Providers, Depends(get_providers)]
Way = Literal["written", "guided", "spoken", "page", "file"]
Title = Annotated[str, Field(max_length=MAX_TITLE_CHARS)]


class EntryCreate(BaseModel):
    # `guided` starts from the one prompt Ljós offers now (GET /journal). The server
    # works the prompt out itself; none is taken from the request.
    # `spoken` is a recording that is already a `voice_note` source (POST /sources).
    way: Literal["written", "guided", "spoken"] = "written"
    body: str = ""
    title: Title | None = None
    # The day the entry is about; left out, it is now.
    occurred_at: datetime.datetime | None = None
    # For `spoken`: the source the recording became.
    source_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def source_only_when_spoken(self) -> "EntryCreate":
        if (self.source_id is not None) != (self.way in entries.ATTACHABLE):
            raise ValueError("give source_id with a spoken entry, and only then")
        return self


class EntrySave(BaseModel):
    """The draft as it now stands. Anything left out stays as it was."""

    body: str | None = None
    title: Title | None = None
    occurred_at: datetime.datetime | None = None


class EntrySummary(BaseModel):
    id: uuid.UUID
    way: Way
    title: str | None
    occurred_at: datetime.datetime
    created_at: datetime.datetime
    updated_at: datetime.datetime
    # Set once the owner has sent the entry to the atlas.
    finished_at: datetime.datetime | None
    # The source the entry became, and where that source is in the pipeline.
    source_id: uuid.UUID | None
    source_kind: SourceKind | None
    source_status: SourceStatus | None
    # The entry's opening words.
    excerpt: str
    # The line Ljós offered for a guided entry. His words, never part of the entry.
    prompt: str | None


class EntryOut(EntrySummary):
    body: str


class PromptOut(BaseModel):
    # `thread`: from something the last conversation left open. `open`: a fixed line.
    kind: Literal["thread", "open"]
    text: str


class JournalList(BaseModel):
    # Newest first. A day without an entry is simply absent.
    entries: list[EntrySummary]
    # The one prompt Ljós offers for a guided entry now; none before the first meeting.
    prompt: PromptOut | None


def _fields(entry: JournalEntry, source: Source | None) -> dict[str, object]:
    return {
        "id": entry.id,
        "way": entry.way,
        "title": entry.title,
        "occurred_at": entry.occurred_at,
        "created_at": entry.created_at,
        "updated_at": entry.updated_at,
        "finished_at": entry.finished_at,
        "source_id": entry.source_id,
        "source_kind": SourceKind(source.kind) if source else None,
        "source_status": SourceStatus(source.status) if source else None,
        "excerpt": entries.excerpt(entry.body),
        "prompt": entry.prompt,
    }


def _out(db: Session, entry: JournalEntry) -> EntryOut:
    source = db.get(Source, entry.source_id) if entry.source_id else None
    return EntryOut(**_fields(entry, source), body=entry.body)


def _entry(db: Session, entry_id: uuid.UUID, *, lock: bool = False) -> JournalEntry:
    entry = db.get(JournalEntry, entry_id, with_for_update=lock)
    if entry is None:
        raise ApiError(404, "entry_not_found", "No such journal entry.")
    return entry


def _refused(error: JournalError) -> ApiError:
    return ApiError(error.status, error.code, error.message)


@router.post("/journal", status_code=201)
def start_entry(body: EntryCreate, auth: AuthDep, db: DbDep) -> EntryOut:
    offered = prompt.build(db) if body.way == entries.GUIDED else None
    if body.way == entries.GUIDED and offered is None:
        raise ApiError(409, "no_prompt", "There is no prompt to write from just now.")
    try:
        if body.source_id is not None:
            source = db.get(Source, body.source_id)
            if source is None:
                raise ApiError(404, "source_not_found", "No such source.")
            entry = entries.attach(db, auth.user_id, way=body.way, source=source)
        else:
            entry = entries.start(
                db,
                auth.user_id,
                way=body.way,
                body=body.body,
                title=body.title,
                occurred_at=body.occurred_at,
                prompt=offered,
            )
    except JournalError as error:
        raise _refused(error) from error
    log.info("journal.started", entry_id=str(entry.id), way=entry.way)
    return _out(db, entry)


@router.get("/journal")
def list_entries(db: DbDep) -> JournalList:
    offered = prompt.build(db)
    return JournalList(
        entries=[EntrySummary(**_fields(entry, source)) for entry, source in entries.listing(db)],
        prompt=PromptOut(kind=offered.kind, text=offered.text) if offered else None,
    )


@router.get("/journal/{entry_id}")
def get_entry(entry_id: uuid.UUID, db: DbDep) -> EntryOut:
    return _out(db, _entry(db, entry_id))


@router.put("/journal/{entry_id}")
def save_entry(entry_id: uuid.UUID, body: EntrySave, db: DbDep) -> EntryOut:
    """Autosave. Never logged: a save says nothing but that the owner is writing."""
    entry = _entry(db, entry_id, lock=True)
    try:
        entries.save(db, entry, body=body.body, title=body.title, occurred_at=body.occurred_at)
    except JournalError as error:
        raise _refused(error) from error
    return _out(db, entry)


@router.post("/journal/{entry_id}/finish")
def finish_entry(entry_id: uuid.UUID, db: DbDep, providers: ProvidersDep) -> EntryOut:
    """Send the entry to the atlas: it becomes a source and is queued."""
    # Locked, so two presses of "done" cannot make two sources.
    entry = _entry(db, entry_id, lock=True)
    try:
        source = entries.finish(db, entry, providers.blobs)
    except JournalError as error:
        raise _refused(error) from error
    log.info("journal.finished", entry_id=str(entry.id), source_id=str(source.id))
    return _out(db, entry)


@router.delete("/journal/{entry_id}", status_code=204)
def discard_entry(entry_id: uuid.UUID, db: DbDep) -> None:
    entry = _entry(db, entry_id, lock=True)
    try:
        entries.discard(db, entry)
    except JournalError as error:
        raise _refused(error) from error
    log.info("journal.discarded", entry_id=str(entry_id))
