"""Practices (plan v2 section 9.7): the owner's library, and the times they did one.

Nothing here gives advice. A session is the owner's own record: started, ended and
noted by them.
"""

import datetime
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.db.models import Practice, PracticeSession
from atlas.graph.store import load_graph
from atlas.logging import get_logger
from atlas.practices import built_in, generate, library, sessions
from atlas.practices.errors import PracticeError
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers

router = APIRouter(tags=["practices"])
log = get_logger("atlas.api.practices")
ProvidersDep = Annotated[Providers, Depends(get_providers)]

PracticeKind = Literal["meditation", "breathwork", "guided", "other"]
Origin = Literal["built_in", "generated", "link"]
PracticeStatus = Literal["draft", "ready"]
Minutes = Annotated[int, Field(ge=1, le=library.MAX_MINUTES)]


def refused(error: PracticeError) -> ApiError:
    return ApiError(error.status, error.code, error.message)


class PracticeOut(BaseModel):
    id: uuid.UUID
    kind: PracticeKind
    title: str
    origin: Origin
    # The words of a built-in or generated practice; empty for a link.
    script: str
    url: str | None
    minutes: int | None
    # A generated practice is a draft until the owner has read it and kept it.
    status: PracticeStatus
    # The coping tool in the atlas the owner linked it to, if any.
    coping_tool_id: uuid.UUID | None
    # Its name, while it is still in the atlas.
    coping_tool_name: str | None = None
    # For a generated practice: the names of the atlas items it was written around
    # that are still in the atlas.
    written_around: list[str] = []


Outcome = Literal["written", "refused", "nothing"]


class CopingTool(BaseModel):
    id: uuid.UUID
    name: str


class PracticeList(BaseModel):
    practices: list[PracticeOut]
    # The coping tools in the atlas a practice can be linked to.
    coping_tools: list[CopingTool] = []
    # A script is being written.
    generating: bool = False
    # What became of the latest asking: a draft was written, a script came and was not
    # kept, or the atlas had nothing recent to write around.
    last_generation: Outcome | None = None


class Generating(BaseModel):
    generating: bool


class PracticeCreate(BaseModel):
    """A practice that lives in an app or on a page of the owner's own."""

    title: str = Field(max_length=library.MAX_TITLE_CHARS)
    url: str = Field(max_length=library.MAX_URL_CHARS)
    kind: PracticeKind = "other"
    minutes: Minutes | None = None


class PracticeEdit(BaseModel):
    title: str | None = Field(default=None, max_length=library.MAX_TITLE_CHARS)
    url: str | None = Field(default=None, max_length=library.MAX_URL_CHARS)
    kind: PracticeKind | None = None
    minutes: Minutes | None = None
    # For a generated practice: the owner's own wording of it.
    script: str | None = Field(default=None, max_length=library.MAX_SCRIPT_CHARS)
    # The owner has read a generated draft and keeps it.
    reviewed: Literal[True] | None = None
    # Link it to a coping tool in the atlas; null takes the link away.
    coping_tool_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def something(self) -> "PracticeEdit":
        if not self.model_fields_set:
            raise ValueError("give something to change")
        return self


class SessionOut(BaseModel):
    id: uuid.UUID
    practice_id: uuid.UUID
    started_at: datetime.datetime
    ended_at: datetime.datetime | None
    before_check_in_id: uuid.UUID | None
    after_check_in_id: uuid.UUID | None
    # The note, once written: a source of its own.
    note_source_id: uuid.UUID | None


class SessionList(BaseModel):
    # Newest first.
    sessions: list[SessionOut]


class SessionCreate(BaseModel):
    practice_id: uuid.UUID
    before_check_in_id: uuid.UUID | None = None


class SessionEdit(BaseModel):
    # The owner is done.
    end: bool = False
    before_check_in_id: uuid.UUID | None = None
    after_check_in_id: uuid.UUID | None = None
    # A few words of the owner's own. It becomes a source and goes through the pipeline.
    note: str | None = Field(default=None, max_length=sessions.MAX_NOTE_CHARS)


def practice_out(
    row: Practice, names: dict[str, str] | None = None, tools: dict[uuid.UUID, str] | None = None
) -> PracticeOut:
    around = [names[item] for item in row.cited if item in names] if names else []
    tool = (tools or {}).get(row.coping_tool_id) if row.coping_tool_id else None
    return PracticeOut(
        written_around=around,
        coping_tool_name=tool,
        id=row.id,
        kind=row.kind,
        title=row.title,
        origin=row.origin,
        script=row.script,
        url=row.url,
        minutes=row.minutes,
        status=row.status,
        coping_tool_id=row.coping_tool_id,
    )


def _session_out(row: PracticeSession) -> SessionOut:
    return SessionOut(
        id=row.id,
        practice_id=row.practice_id,
        started_at=row.started_at,
        ended_at=row.ended_at,
        before_check_in_id=row.before_check_in_id,
        after_check_in_id=row.after_check_in_id,
        note_source_id=row.note_source_id,
    )


@router.get("/practices")
def list_practices(auth: AuthDep, db: DbDep) -> PracticeList:
    """The owner's library. The built-in set is put there the first time it is read."""
    built_in.ensure(db, auth.user_id)
    rows = library.listing(db)
    names: dict[str, str] = {}
    if any(row.cited for row in rows):
        # Read through the graph store, so a deleted item is not named again.
        names = {str(node.id): node.name for node in load_graph(db).nodes()}
    tools = library.coping_tools(db)
    by_id = {node.id: node.name for node in tools}
    return PracticeList(
        practices=[practice_out(row, names, by_id) for row in rows],
        coping_tools=[CopingTool(id=node.id, name=node.name) for node in tools],
        generating=generate.pending(db),
        last_generation=generate.last_outcome(db),
    )


@router.post("/practices/generate", status_code=202)
def generate_practice(auth: AuthDep, db: DbDep) -> Generating:
    """Ask for one practice to be written from what the atlas has seen lately. It
    arrives as a draft, to be read before it can be used."""
    try:
        generate.enqueue(db, auth.user_id)
    except PracticeError as error:
        raise refused(error) from error
    log.info("practices.generation_queued")
    return Generating(generating=True)


@router.post("/practices", status_code=201)
def create_practice(body: PracticeCreate, auth: AuthDep, db: DbDep) -> PracticeOut:
    try:
        row = library.create_link(
            db, auth.user_id, title=body.title, url=body.url, kind=body.kind, minutes=body.minutes
        )
    except PracticeError as error:
        raise refused(error) from error
    log.info("practices.created", practice_id=str(row.id), origin=row.origin)
    return practice_out(row)


@router.patch("/practices/{practice_id}")
def edit_practice(practice_id: uuid.UUID, body: PracticeEdit, db: DbDep) -> PracticeOut:
    try:
        row = library.change(
            db,
            library.get(db, practice_id),
            title=body.title,
            url=body.url,
            kind=body.kind,
            minutes=body.minutes,
            script=body.script,
            reviewed=body.reviewed,
        )
        if "coping_tool_id" in body.model_fields_set:
            row = library.link(db, row, body.coping_tool_id)
    except PracticeError as error:
        raise refused(error) from error
    return practice_out(row, tools={node.id: node.name for node in library.coping_tools(db)})


@router.delete("/practices/{practice_id}", status_code=204)
def delete_practice(practice_id: uuid.UUID, db: DbDep) -> None:
    try:
        library.remove(db, library.get(db, practice_id))
    except PracticeError as error:
        raise refused(error) from error
    log.info("practices.removed")


@router.get("/practice-sessions")
def list_sessions(
    db: DbDep,
    practice_id: uuid.UUID | None = None,
    since: AwareDatetime | None = None,
    until: AwareDatetime | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> SessionList:
    rows = sessions.listing(db, practice_id=practice_id, since=since, until=until, limit=limit)
    return SessionList(sessions=[_session_out(row) for row in rows])


@router.post("/practice-sessions", status_code=201)
def start_session(body: SessionCreate, auth: AuthDep, db: DbDep) -> SessionOut:
    try:
        row = sessions.start(
            db,
            auth.user_id,
            library.get(db, body.practice_id),
            before_check_in_id=body.before_check_in_id,
        )
    except PracticeError as error:
        raise refused(error) from error
    log.info("practices.session_started", session_id=str(row.id))
    return _session_out(row)


@router.patch("/practice-sessions/{session_id}")
def edit_session(
    session_id: uuid.UUID, body: SessionEdit, db: DbDep, providers: ProvidersDep
) -> SessionOut:
    try:
        row = sessions.change(
            db,
            sessions.get(db, session_id),
            providers.blobs,
            end=body.end,
            before_check_in_id=body.before_check_in_id,
            after_check_in_id=body.after_check_in_id,
            note=body.note,
        )
    except PracticeError as error:
        raise refused(error) from error
    return _session_out(row)


@router.delete("/practice-sessions/{session_id}", status_code=204)
def delete_session(session_id: uuid.UUID, db: DbDep) -> None:
    try:
        sessions.remove(db, sessions.get(db, session_id))
    except PracticeError as error:
        raise refused(error) from error
