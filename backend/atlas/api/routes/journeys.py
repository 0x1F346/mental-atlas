"""Journeys (plan v2 section 9.8): preparing, one still screen in session, and the
days after.

Nothing here gives advice or asks a model anything. A journey's words are the
owner's and are never logged.
"""

import datetime
import tempfile
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from atlas.api.deps import AuthDep, DbDep, SettingsDep
from atlas.api.errors import ApiError
from atlas.db.models import Journey, JourneyEntry, Source
from atlas.journeys import library
from atlas.journeys.errors import JourneyError
from atlas.logging import get_logger
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers

router = APIRouter(tags=["journeys"])
log = get_logger("atlas.api.journeys")
ProvidersDep = Annotated[Providers, Depends(get_providers)]

JourneyStage = Literal["preparing", "ready", "in_session", "integrating", "closed"]
Phase = Literal["preparation", "session", "integration"]
RECORDING_TYPES = ("audio/",)


def refused(error: JourneyError) -> ApiError:
    return ApiError(error.status, error.code, error.message)


class ChecklistItem(BaseModel):
    # Empty for a new item. The standing item's id is "clinicians".
    id: str = Field(default="", max_length=64, pattern=r"^[A-Za-z0-9_-]*$")
    text: str = Field(default="", max_length=library.MAX_LINE_CHARS)
    done: bool = False
    # The standing item cannot be removed or reworded.
    standing: bool = False


class JourneyEntryOut(BaseModel):
    id: uuid.UUID
    phase: Phase
    source_id: uuid.UUID
    # voice_note for a recording made in session; note otherwise.
    source_kind: str
    source_status: str
    created_at: datetime.datetime
    for_therapy: bool


class JourneyOut(BaseModel):
    id: uuid.UUID
    title: str
    planned_for: datetime.datetime | None
    stage: JourneyStage
    intention: str
    setting: str
    sitter_name: str
    sitter_contact: str
    # The owner said they go ahead with no sitter recorded.
    without_sitter: bool
    checklist: list[ChecklistItem]
    grounding_notes: str
    playlist_url: str | None
    started_at: datetime.datetime | None
    ended_at: datetime.datetime | None
    # The owner's word that Ljós may ask about the days after.
    follow_up: bool
    # How many entries the owner marked to bring to therapy.
    for_therapy: int = 0
    entries: list[JourneyEntryOut] = []


class JourneyList(BaseModel):
    # Newest first, without their entries.
    journeys: list[JourneyOut]


class JourneyCreate(BaseModel):
    title: str = Field(max_length=library.MAX_TITLE_CHARS)
    planned_for: AwareDatetime | None = None


class JourneyEdit(BaseModel):
    title: str | None = Field(default=None, max_length=library.MAX_TITLE_CHARS)
    planned_for: AwareDatetime | None = None
    intention: str | None = Field(default=None, max_length=library.MAX_TEXT_CHARS)
    setting: str | None = Field(default=None, max_length=library.MAX_TEXT_CHARS)
    sitter_name: str | None = Field(default=None, max_length=library.MAX_LINE_CHARS)
    sitter_contact: str | None = Field(default=None, max_length=library.MAX_LINE_CHARS)
    checklist: list[ChecklistItem] | None = Field(default=None, max_length=library.MAX_CHECKLIST)
    grounding_notes: str | None = Field(default=None, max_length=library.MAX_TEXT_CHARS)
    playlist_url: str | None = Field(default=None, max_length=2000)
    follow_up: bool | None = None
    # Take the journey to another stage.
    stage: JourneyStage | None = None
    # With `stage: ready`: the owner says they go ahead with no sitter recorded.
    without_sitter: Literal[True] | None = None

    @model_validator(mode="after")
    def something(self) -> "JourneyEdit":
        if not self.model_fields_set:
            raise ValueError("give something to change")
        if self.without_sitter and self.stage != "ready":
            raise ValueError("without_sitter goes with stage ready")
        return self


class EntryCreate(BaseModel):
    """A note of the owner's own. It becomes a source and goes through the pipeline."""

    text: str = Field(max_length=library.MAX_NOTE_CHARS)


class EntryEdit(BaseModel):
    for_therapy: bool


class VoiceNoteCreate(BaseModel):
    content_type: str = Field(max_length=100)


class VoiceNoteTarget(BaseModel):
    entry: JourneyEntryOut
    url: str
    headers: dict[str, str]
    expires_in: int


def _entry_out(entry: JourneyEntry, source: Source) -> JourneyEntryOut:
    return JourneyEntryOut(
        id=entry.id,
        phase=entry.phase,
        source_id=entry.source_id,
        source_kind=source.kind,
        source_status=source.status,
        created_at=entry.created_at,
        for_therapy=entry.for_therapy,
    )


def _out(row: Journey, found: list[tuple[JourneyEntry, Source]], *, full: bool) -> JourneyOut:
    checklist = [
        ChecklistItem(
            id=str(item.get("id", "")),
            text=str(item.get("text", "")),
            done=item.get("done") is True,
            standing=item.get("id") == library.STANDING_ID,
        )
        for item in library.checklist_of(row.checklist, row.checklist)
    ]
    return JourneyOut(
        id=row.id,
        title=row.title,
        planned_for=row.planned_for,
        stage=row.stage,
        intention=row.intention,
        setting=row.setting,
        sitter_name=row.sitter_name,
        sitter_contact=row.sitter_contact,
        without_sitter=row.sitter_override_at is not None and not library.has_sitter(row),
        checklist=checklist,
        grounding_notes=row.grounding_notes,
        playlist_url=row.playlist_url,
        started_at=row.started_at,
        ended_at=row.ended_at,
        follow_up=row.follow_up,
        for_therapy=sum(1 for entry, _ in found if entry.for_therapy),
        entries=[_entry_out(entry, source) for entry, source in found] if full else [],
    )


@router.get("/journeys")
def list_journeys(db: DbDep) -> JourneyList:
    rows = library.listing(db)
    return JourneyList(journeys=[_out(row, library.entries(db, row), full=False) for row in rows])


@router.post("/journeys", status_code=201)
def create_journey(body: JourneyCreate, auth: AuthDep, db: DbDep) -> JourneyOut:
    try:
        row = library.create(db, auth.user_id, title=body.title, planned_for=body.planned_for)
    except JourneyError as error:
        raise refused(error) from error
    log.info("journeys.created", journey_id=str(row.id))
    return _out(row, [], full=True)


@router.get("/journeys/{journey_id}")
def get_journey(journey_id: uuid.UUID, db: DbDep) -> JourneyOut:
    try:
        row = library.get(db, journey_id)
    except JourneyError as error:
        raise refused(error) from error
    return _out(row, library.entries(db, row), full=True)


@router.patch("/journeys/{journey_id}")
def edit_journey(
    journey_id: uuid.UUID, body: JourneyEdit, db: DbDep, providers: ProvidersDep
) -> JourneyOut:
    sent: dict[str, Any] = {
        name: getattr(body, name)
        for name in body.model_fields_set
        if name not in ("stage", "without_sitter")
    }
    if "checklist" in sent and body.checklist is not None:
        sent["checklist"] = [item.model_dump() for item in body.checklist]
    keys: list[str] = []
    try:
        row = library.get(db, journey_id)
        before = row.stage
        if sent:
            library.edit(db, row, sent)
        if body.stage is not None:
            library.move(db, row, body.stage, without_sitter=bool(body.without_sitter))
            if before == library.IN_SESSION and row.stage == library.INTEGRATING:
                # What was recorded in session is processed only now.
                with tempfile.TemporaryDirectory(prefix="atlas-") as workdir:
                    keys = library.release(db, row, providers.blobs, Path(workdir))
    except JourneyError as error:
        raise refused(error) from error
    for key in keys:
        providers.blobs.delete(key)
    if row.stage != before:
        log.info("journeys.moved", journey_id=str(row.id), stage=row.stage)
    return _out(row, library.entries(db, row), full=True)


@router.delete("/journeys/{journey_id}", status_code=204)
def delete_journey(journey_id: uuid.UUID, db: DbDep) -> None:
    try:
        library.remove(db, library.get(db, journey_id))
    except JourneyError as error:
        raise refused(error) from error
    log.info("journeys.removed", journey_id=str(journey_id))


@router.post("/journeys/{journey_id}/entries", status_code=201)
def add_entry(
    journey_id: uuid.UUID, body: EntryCreate, db: DbDep, providers: ProvidersDep
) -> JourneyEntryOut:
    try:
        row = library.get(db, journey_id)
        entry = library.add_note(db, row, providers.blobs, body.text)
    except JourneyError as error:
        raise refused(error) from error
    source = db.get(Source, entry.source_id)
    assert source is not None
    log.info("journeys.entry_added", journey_id=str(row.id), phase=entry.phase)
    return _entry_out(entry, source)


@router.patch("/journeys/{journey_id}/entries/{entry_id}")
def edit_entry(
    journey_id: uuid.UUID, entry_id: uuid.UUID, body: EntryEdit, db: DbDep
) -> JourneyEntryOut:
    try:
        row = library.get(db, journey_id)
        entry = library.flag(db, library.get_entry(db, row, entry_id), body.for_therapy)
    except JourneyError as error:
        raise refused(error) from error
    source = db.get(Source, entry.source_id)
    if source is None:
        raise ApiError(404, "entry_not_found", "No such entry.")
    return _entry_out(entry, source)


@router.post("/journeys/{journey_id}/voice-notes", status_code=201)
def start_voice_note(
    journey_id: uuid.UUID,
    body: VoiceNoteCreate,
    db: DbDep,
    providers: ProvidersDep,
    settings: SettingsDep,
) -> VoiceNoteTarget:
    """Where to send a recording made in session. It is kept and not processed until
    the session is over."""
    content_type = body.content_type.split(";")[0].strip().lower()
    if not content_type.startswith(RECORDING_TYPES):
        raise ApiError(415, "unsupported_media_type", "A voice note is a sound recording.")
    try:
        row = library.get(db, journey_id)
        entry, key = library.start_voice_note(db, row, content_type)
    except JourneyError as error:
        raise refused(error) from error
    source = db.get(Source, entry.source_id)
    assert source is not None
    ttl = settings.signed_link_ttl_seconds
    return VoiceNoteTarget(
        entry=_entry_out(entry, source),
        url=providers.blobs.signed_upload_url(key, content_type, ttl),
        headers={"Content-Type": content_type},
        expires_in=ttl,
    )
