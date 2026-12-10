"""The library (plan v2 section 9.10): what the owner reads, listens to or watches,
and the passages they marked.

A highlight's text is the author's words. It is stored and shown back to the owner
and goes nowhere else. Titles and passages are never logged.
"""

import datetime
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.db.models import Highlight, LibraryItem
from atlas.library import shelf
from atlas.library.errors import LibraryError
from atlas.logging import get_logger
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers

router = APIRouter(tags=["library"])
log = get_logger("atlas.api.library")
ProvidersDep = Annotated[Providers, Depends(get_providers)]

Kind = Literal["book", "article", "podcast", "video", "other"]
State = Literal["want", "reading", "finished", "set_aside"]


def refused(error: LibraryError) -> ApiError:
    return ApiError(error.status, error.code, error.message)


class HighlightOut(BaseModel):
    id: uuid.UUID
    # The author's words, as the owner kept them. Shown to the owner and to nothing else.
    text: str
    location: str
    # The owner's note on it: a source of its own.
    note_source_id: uuid.UUID | None
    created_at: datetime.datetime


class LibraryItemOut(BaseModel):
    id: uuid.UUID
    kind: Kind
    title: str
    creator: str
    state: State
    started_on: datetime.date | None
    finished_on: datetime.date | None
    # The owner's own reason.
    why: str
    highlight_count: int = 0
    highlights: list[HighlightOut] = []


class LibraryList(BaseModel):
    # Newest first, without their highlights.
    items: list[LibraryItemOut]


class LibraryItemCreate(BaseModel):
    kind: Kind = "book"
    title: str = Field(max_length=shelf.MAX_TITLE_CHARS)
    creator: str = Field(default="", max_length=shelf.MAX_CREATOR_CHARS)
    state: State = "want"
    why: str = Field(default="", max_length=shelf.MAX_WHY_CHARS)


class LibraryItemEdit(BaseModel):
    kind: Kind | None = None
    title: str | None = Field(default=None, max_length=shelf.MAX_TITLE_CHARS)
    creator: str | None = Field(default=None, max_length=shelf.MAX_CREATOR_CHARS)
    state: State | None = None
    started_on: datetime.date | None = None
    finished_on: datetime.date | None = None
    why: str | None = Field(default=None, max_length=shelf.MAX_WHY_CHARS)

    @model_validator(mode="after")
    def something(self) -> "LibraryItemEdit":
        if not self.model_fields_set:
            raise ValueError("give something to change")
        return self


class HighlightCreate(BaseModel):
    # The passage, as the author wrote it. It never enters the atlas.
    text: str = Field(max_length=shelf.MAX_HIGHLIGHT_CHARS)
    # A page, a chapter, a minute.
    location: str = Field(default="", max_length=shelf.MAX_LOCATION_CHARS)
    # The owner's own words about it. These become a note and go through the pipeline.
    note: str = Field(default="", max_length=shelf.MAX_NOTE_CHARS)


class HighlightNote(BaseModel):
    note: str = Field(max_length=shelf.MAX_NOTE_CHARS)


def _highlight_out(row: Highlight) -> HighlightOut:
    return HighlightOut(
        id=row.id,
        text=row.text,
        location=row.location,
        note_source_id=row.note_source_id,
        created_at=row.created_at,
    )


def _out(row: LibraryItem, marked: list[Highlight] | None = None, count: int = 0) -> LibraryItemOut:
    return LibraryItemOut(
        id=row.id,
        kind=row.kind,
        title=row.title,
        creator=row.creator,
        state=row.state,
        started_on=row.started_on,
        finished_on=row.finished_on,
        why=row.why,
        highlight_count=len(marked) if marked is not None else count,
        highlights=[_highlight_out(one) for one in marked or []],
    )


@router.get("/library")
def list_library(db: DbDep) -> LibraryList:
    counts = shelf.counts(db)
    return LibraryList(items=[_out(row, count=counts.get(row.id, 0)) for row in shelf.listing(db)])


@router.post("/library", status_code=201)
def create_library_item(body: LibraryItemCreate, auth: AuthDep, db: DbDep) -> LibraryItemOut:
    try:
        row = shelf.create(
            db,
            auth.user_id,
            kind=body.kind,
            title=body.title,
            creator=body.creator,
            state=body.state,
            why=body.why,
        )
    except LibraryError as error:
        raise refused(error) from error
    log.info("library.item_added", item_id=str(row.id), kind=row.kind)
    return _out(row, [])


@router.get("/library/{item_id}")
def get_library_item(item_id: uuid.UUID, db: DbDep) -> LibraryItemOut:
    try:
        row = shelf.get(db, item_id)
    except LibraryError as error:
        raise refused(error) from error
    return _out(row, shelf.highlights(db, row))


@router.patch("/library/{item_id}")
def edit_library_item(item_id: uuid.UUID, body: LibraryItemEdit, db: DbDep) -> LibraryItemOut:
    sent: dict[str, Any] = {name: getattr(body, name) for name in body.model_fields_set}
    try:
        row = shelf.edit(db, shelf.get(db, item_id), sent)
    except LibraryError as error:
        raise refused(error) from error
    return _out(row, shelf.highlights(db, row))


@router.delete("/library/{item_id}", status_code=204)
def delete_library_item(item_id: uuid.UUID, db: DbDep) -> None:
    try:
        shelf.remove(db, shelf.get(db, item_id))
    except LibraryError as error:
        raise refused(error) from error
    log.info("library.item_removed", item_id=str(item_id))


@router.post("/library/{item_id}/highlights", status_code=201)
def add_highlight(
    item_id: uuid.UUID, body: HighlightCreate, db: DbDep, providers: ProvidersDep
) -> HighlightOut:
    try:
        row = shelf.get(db, item_id)
        made = shelf.add_highlight(
            db, row, providers.blobs, text=body.text, location=body.location, note=body.note
        )
    except LibraryError as error:
        raise refused(error) from error
    log.info("library.highlight_added", item_id=str(row.id), noted=made.note_source_id is not None)
    return _highlight_out(made)


@router.patch("/library/{item_id}/highlights/{highlight_id}")
def note_highlight(
    item_id: uuid.UUID,
    highlight_id: uuid.UUID,
    body: HighlightNote,
    db: DbDep,
    providers: ProvidersDep,
) -> HighlightOut:
    """Add the owner's note to a highlight that has none."""
    try:
        found = shelf.get_highlight(db, shelf.get(db, item_id), highlight_id)
        shelf.note_highlight(db, found, providers.blobs, body.note)
    except LibraryError as error:
        raise refused(error) from error
    return _highlight_out(found)


@router.delete("/library/{item_id}/highlights/{highlight_id}", status_code=204)
def delete_highlight(item_id: uuid.UUID, highlight_id: uuid.UUID, db: DbDep) -> None:
    try:
        shelf.remove_highlight(db, shelf.get_highlight(db, shelf.get(db, item_id), highlight_id))
    except LibraryError as error:
        raise refused(error) from error
