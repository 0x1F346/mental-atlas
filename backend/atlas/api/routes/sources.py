"""Sources: upload, status, transcript, speaker roles, reprocessing and retraction."""

import datetime
import json
import tempfile
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.api.deps import AuthDep, DbDep, SettingsDep
from atlas.api.errors import ApiError
from atlas.db.live import with_trials
from atlas.db.models import MediaFile, ProviderCall, Run, Segment, Source, Speaker
from atlas.db.session import user_session
from atlas.domain import costs
from atlas.domain.generated.vocabulary import SourceKind, SourceStatus, SpeakerRole
from atlas.journeys import library as journeys
from atlas.logging import get_logger
from atlas.pipeline import bulk, queue, sources
from atlas.pipeline import models as model_choice
from atlas.pipeline.ingest import MAX_VOICES
from atlas.pipeline.sources import DuplicateSource
from atlas.pipeline.speakers import apply_roles, valid_assignment
from atlas.pipeline.stages import STATUS_DURING, Stage
from atlas.pipeline.test_data import BlobError, parse_test_data
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers
from atlas.questions.store import question_answered_by
from atlas.settings import Settings, get_settings

router = APIRouter(tags=["sources"])
log = get_logger("atlas.api.sources")

ProvidersDep = Annotated[Providers, Depends(get_providers)]
UPLOAD_TYPES = ("audio/", "video/", "text/plain")
# The commit, embed and place stages only replay the concepts stage's output.
REPROCESSABLE = frozenset(
    {
        Stage.MEDIA,
        Stage.TRANSCRIBE,
        Stage.CLEAN_TURNS,
        Stage.SEGMENT_TEXT,
        Stage.IMPORT,
        Stage.SPEAKERS,
        Stage.STATEMENTS,
        Stage.CONCEPTS,
    }
)


class SourceCreate(BaseModel):
    kind: SourceKind
    title: str = Field(min_length=1, max_length=200)
    # With its time zone: a time without one would be read as the server's.
    occurred_at: AwareDatetime
    expected_names: list[str] = Field(default_factory=list, max_length=200)
    # Either pasted text, or the content type of a file the browser will upload.
    text: str | None = Field(default=None, min_length=1)
    content_type: str | None = None
    # Or test data: concepts by type, such as {"person": [...], "feeling": [...]}.
    # See atlas/pipeline/test_data.py for the format.
    test_data: dict[str, Any] | None = None
    # The model per use for this source, such as {"concepts": "claude-opus-5-5"}.
    # Anything left out follows the defaults. See GET /model-choices.
    models: dict[str, str] | None = None
    # Extract through the provider's batch interface: half the price, and the answers
    # can take up to a day. For a backlog; not for something the owner waits for.
    bulk: bool | None = None
    # How many voices a recording has, when it is not what its kind implies: a therapy
    # session with a third person in the room is 3.
    voices: int | None = Field(default=None, ge=1, le=MAX_VOICES)

    @model_validator(mode="after")
    def one_input(self) -> "SourceCreate":
        given = [self.text is not None, self.content_type is not None, self.test_data is not None]
        if sum(given) != 1:
            raise ValueError("give exactly one of text, content_type or test_data")
        if self.voices is not None and self.content_type is None:
            raise ValueError("voices goes with a recording")
        if (self.kind is SourceKind.TEST_DATA) != (self.test_data is not None):
            raise ValueError("the kind test_data goes with test_data, and with nothing else")
        return self


class SpendOut(BaseModel):
    """What provider calls used and an estimate of their cost. Counts only."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    audio_ms: int = 0
    # US dollars at the configured prices; a lower bound while `unpriced_calls` > 0.
    cost_usd: float = 0.0
    unpriced_calls: int = 0


class SourceEdit(BaseModel):
    """A change to a source's own details. Give at least one."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    occurred_at: datetime.datetime | None = None

    @model_validator(mode="after")
    def something(self) -> "SourceEdit":
        if self.title is None and self.occurred_at is None:
            raise ValueError("give a title or a date")
        return self


class StageOut(BaseModel):
    stage: str
    status: str
    error: str | None
    started_at: datetime.datetime
    finished_at: datetime.datetime | None
    model: str | None = None
    effort: str | None = None
    # Every model that answered a call of this run, the fallback model included.
    models: list[str] = Field(default_factory=list)
    spend: SpendOut = Field(default_factory=SpendOut)


class SourceOut(BaseModel):
    id: uuid.UUID
    kind: SourceKind
    title: str
    occurred_at: datetime.datetime
    status: SourceStatus
    language: str | None
    created_at: datetime.datetime
    duration_ms: int | None = None
    audio_media_id: uuid.UUID | None = None
    stages: list[StageOut] = Field(default_factory=list)
    # Every call made for this source: failed attempts, repeats and retracted runs included.
    total_spend: SpendOut | None = None
    # The part of the total that trials (model comparisons) cost.
    trial_spend: SpendOut | None = None
    # The model and effort per use that the next run of this source will take.
    models: dict[str, str] = Field(default_factory=dict)
    # Extracted through the provider's batch interface: cheaper, and slower.
    bulk: bool = False
    # For an answer: the question it was written to. A model's words, never evidence.
    question: str | None = None


class UploadTarget(BaseModel):
    url: str
    method: str = "PUT"
    headers: dict[str, str]
    expires_in: int


class SourceCreated(BaseModel):
    source: SourceOut
    upload: UploadTarget | None


class SpeakerOut(BaseModel):
    id: uuid.UUID
    label: str
    role: SpeakerRole | None
    method: str | None
    confidence: float | None
    first_start_ms: int | None


class SegmentOut(BaseModel):
    id: uuid.UUID
    idx: int
    speaker_id: uuid.UUID
    start_ms: int | None
    end_ms: int | None
    start_char: int
    end_char: int
    text: str


class TranscriptOut(BaseModel):
    source_id: uuid.UUID
    speakers: list[SpeakerOut]
    segments: list[SegmentOut]
    # Acknowledgement turns that turn cleanup left out of the segments.
    removed_turns: int = 0


class SpeakerRoles(BaseModel):
    roles: dict[uuid.UUID, SpeakerRole]


class ReprocessRequest(BaseModel):
    stage: Stage
    # Change the source's models before running again. Left out: keep what it has.
    models: dict[str, str] | None = None


class ModelChoices(BaseModel):
    """What can be chosen for a run, and what a run takes when nothing is chosen."""

    models: list[str]
    efforts: list[str]
    defaults: dict[str, str]
    # US dollars per million tokens: {"input": ..., "output": ...} per model.
    prices: dict[str, dict[str, float]]


def _choice(settings: Settings, source: Source, choice: dict[str, str] | None) -> None:
    """Keep the owner's model choice on the source, refusing anything not offered."""
    if choice is None:
        return
    try:
        model_choice.set_for_source(source, model_choice.validate_choice(settings, choice))
    except model_choice.InvalidChoice as error:
        raise ApiError(422, "model_not_offered", str(error)) from error


def _source(db: Session, source_id: uuid.UUID) -> Source:
    source = db.get(Source, source_id)
    if source is None:
        raise ApiError(404, "source_not_found", "No such source.")
    return source


def _spend(calls: list[ProviderCall], prices: costs.Prices) -> SpendOut:
    return SpendOut.model_validate(costs.total(calls, prices), from_attributes=True)


def _out(db: Session, source: Source, with_stages: bool = False) -> SourceOut:
    audio = db.scalars(
        select(MediaFile).where(MediaFile.source_id == source.id, MediaFile.role == "audio")
    ).first()
    stages: list[StageOut] = []
    total_spend: SpendOut | None = None
    trial_spend: SpendOut | None = None
    if with_stages:
        calls = list(db.scalars(select(ProviderCall).where(ProviderCall.source_id == source.id)))
        by_run: dict[uuid.UUID | None, list[ProviderCall]] = {}
        for call in calls:
            by_run.setdefault(call.run_id, []).append(call)
        prices = get_settings().prices
        total_spend = _spend(calls, prices)
        trial_runs = set(
            db.scalars(
                with_trials(
                    select(Run.id).where(Run.source_id == source.id, Run.trial_id.is_not(None))
                )
            )
        )
        trial_spend = _spend([c for c in calls if c.run_id in trial_runs], prices)
        latest: dict[str, Run] = {}
        runs = db.scalars(
            select(Run).where(Run.source_id == source.id).order_by(Run.started_at, Run.id)
        )
        for run in runs:
            if run.status != "retracted":
                latest[run.kind] = run
        stages = [
            StageOut(
                stage=run.kind,
                status=run.status,
                error=run.error,
                started_at=run.started_at,
                finished_at=run.finished_at,
                model=run.model,
                effort=run.effort,
                models=sorted(
                    {c.model for c in by_run.get(run.id, []) if c.provider == "anthropic"}
                ),
                spend=_spend(by_run.get(run.id, []), prices),
            )
            for run in latest.values()
        ]
    return SourceOut(
        id=source.id,
        kind=SourceKind(source.kind),
        title=source.title,
        occurred_at=source.occurred_at,
        status=SourceStatus(source.status),
        language=source.language,
        created_at=source.created_at,
        duration_ms=audio.duration_ms if audio else None,
        audio_media_id=audio.id if audio else None,
        stages=stages,
        total_spend=total_spend,
        trial_spend=trial_spend,
        models=model_choice.for_source(get_settings(), source).as_choice(),
        bulk=bulk.wanted(source),
        question=question_answered_by(db, source),
    )


def _duplicate(error: DuplicateSource) -> ApiError:
    return ApiError(
        409,
        "duplicate_source",
        "This file has already been uploaded.",
        source_id=str(error.existing_source_id),
    )


@router.get("/model-choices")
def model_choices(settings: SettingsDep) -> ModelChoices:
    return ModelChoices(
        models=settings.model_choices,
        efforts=list(model_choice.EFFORTS),
        defaults=model_choice.defaults(settings).as_choice(),
        prices={
            model: {key: rates[key] for key in ("input", "output") if key in rates}
            for model, rates in settings.prices.items()
            if model in settings.model_choices
        },
    )


@router.post("/sources", status_code=201)
def create_source(
    body: SourceCreate, auth: AuthDep, db: DbDep, providers: ProvidersDep, settings: SettingsDep
) -> SourceCreated:
    if body.kind is SourceKind.CHAT:
        # A conversation is made by talking with Ljós, never by an upload.
        raise ApiError(422, "kind_not_uploadable", "A conversation cannot be uploaded.")
    if body.kind is SourceKind.CHECK_IN:
        # A check-in note is written on a check-in (POST /check-ins).
        raise ApiError(422, "kind_not_uploadable", "A check-in note is written on a check-in.")
    if body.kind is SourceKind.NOTE:
        # A note is written where it belongs: on a practice session, a journey.
        raise ApiError(422, "kind_not_uploadable", "A note is written on what it is about.")
    if body.kind is SourceKind.ANSWER:
        # An answer is typed under the question it answers.
        raise ApiError(422, "kind_not_uploadable", "An answer is written under its question.")
    names = [name.strip() for name in body.expected_names if name.strip()]
    if body.test_data is not None:
        try:
            parse_test_data(body.test_data)
        except BlobError as error:
            # The message names where the problem is; it never repeats what was sent.
            raise ApiError(422, "invalid_test_data", str(error)) from error
        payload = json.dumps(body.test_data, sort_keys=True).encode()
        try:
            source = sources.create_test_data_source(
                db,
                auth.user_id,
                providers.blobs,
                title=body.title,
                occurred_at=body.occurred_at,
                payload=payload,
            )
        except DuplicateSource as error:
            raise _duplicate(error) from error
        log.info("source.created", source_id=source.id, kind=source.kind, input="test_data")
        return SourceCreated(source=_out(db, source), upload=None)
    if body.text is not None:
        try:
            source = sources.create_text_source(
                db,
                auth.user_id,
                providers.blobs,
                kind=body.kind,
                title=body.title,
                occurred_at=body.occurred_at,
                text=body.text,
                expected_names=names,
            )
        except DuplicateSource as error:
            raise _duplicate(error) from error
        _choice(settings, source, body.models)
        bulk.mark(source, bool(body.bulk))
        log.info("source.created", source_id=source.id, kind=body.kind, input="text")
        return SourceCreated(source=_out(db, source), upload=None)

    content_type = (body.content_type or "").split(";")[0].strip().lower()
    if not content_type.startswith(UPLOAD_TYPES):
        raise ApiError(415, "unsupported_media_type", "Upload audio, video or plain text.")
    source, media = sources.create_source(
        db,
        auth.user_id,
        kind=body.kind,
        title=body.title,
        occurred_at=body.occurred_at,
        expected_names=names,
        mime_type=content_type,
    )
    _choice(settings, source, body.models)
    bulk.mark(source, bool(body.bulk))
    sources.set_voices(source, body.voices)
    ttl = settings.signed_link_ttl_seconds
    upload = UploadTarget(
        url=providers.blobs.signed_upload_url(media.storage_key, content_type, ttl),
        headers={"Content-Type": content_type},
        expires_in=ttl,
    )
    log.info("source.created", source_id=source.id, kind=body.kind, input="file")
    return SourceCreated(source=_out(db, source), upload=upload)


@router.post("/sources/{source_id}/complete")
def complete_upload(source_id: uuid.UUID, auth: AuthDep, providers: ProvidersDep) -> SourceOut:
    duplicate: DuplicateSource | None = None
    with tempfile.TemporaryDirectory(prefix="atlas-") as workdir, user_session(auth.user_id) as db:
        # Locked, so two confirmations of one upload cannot both queue processing.
        source = db.get(Source, source_id, with_for_update=True)
        if source is None:
            raise ApiError(404, "source_not_found", "No such source.")
        if source.status != SourceStatus.UPLOADED.value:
            raise ApiError(409, "already_completed", "This upload was already confirmed.")
        if journeys.held(db, source.id):
            # Recorded in a journey's session: not processed until it is over.
            raise ApiError(409, "journey_in_session", "This is kept until the session is over.")
        try:
            sources.complete_upload(db, source, providers.blobs, Path(workdir))
        except FileNotFoundError as error:
            raise ApiError(409, "upload_missing", "The file has not been uploaded yet.") from error
        except DuplicateSource as error:
            # The same file is already a source: drop this one and point at the original.
            duplicate = error
            keys = sources.retract(db, source.id)
        else:
            return _out(db, source)
    for key in keys:
        providers.blobs.delete(key)
    raise _duplicate(duplicate)


@router.get("/sources")
def list_sources(db: DbDep) -> list[SourceOut]:
    rows = db.scalars(select(Source).order_by(Source.occurred_at.desc(), Source.id.desc()))
    return [_out(db, source) for source in rows]


@router.get("/sources/{source_id}")
def get_source(source_id: uuid.UUID, db: DbDep) -> SourceOut:
    return _out(db, _source(db, source_id), with_stages=True)


@router.patch("/sources/{source_id}")
def edit_source(source_id: uuid.UUID, body: SourceEdit, auth: AuthDep, db: DbDep) -> SourceOut:
    """Change a source's title or date.

    The source's own row changes at once. What the atlas holds from it (when each
    statement was said, first and last seen) follows in a worker job, so the worker
    stays the only writer of the atlas.
    """
    source = _source(db, source_id)
    if body.title is not None:
        source.title = body.title.strip() or source.title
    if body.occurred_at is not None and body.occurred_at != source.occurred_at:
        if body.occurred_at.tzinfo is None:
            raise ApiError(422, "date_needs_zone", "Give the date with its time zone.")
        source.occurred_at = body.occurred_at
        queue.enqueue_item(db, auth.user_id, {"action": queue.REDATE, "source_id": str(source.id)})
        log.info("source.redated", source_id=source.id)
    db.flush()
    return _out(db, source, with_stages=True)


@router.get("/sources/{source_id}/transcript")
def get_transcript(source_id: uuid.UUID, db: DbDep) -> TranscriptOut:
    source = _source(db, source_id)
    segments = db.scalars(
        select(Segment).where(Segment.source_id == source.id).order_by(Segment.idx)
    ).all()
    first_start: dict[uuid.UUID, int | None] = {}
    for segment in segments:
        first_start.setdefault(segment.speaker_id, segment.start_ms)
    speakers = db.scalars(
        select(Speaker).where(Speaker.source_id == source.id).order_by(Speaker.provider_label)
    )
    cleanup = db.scalars(
        select(Run)
        .where(
            Run.source_id == source.id,
            Run.kind == Stage.CLEAN_TURNS.value,
            Run.status == "succeeded",
        )
        .order_by(Run.started_at.desc(), Run.id.desc())
    ).first()
    removed = len((cleanup.raw_output or {}).get("dropped", [])) if cleanup else 0
    return TranscriptOut(
        source_id=source.id,
        removed_turns=removed,
        speakers=[
            SpeakerOut(
                id=s.id,
                label=s.provider_label,
                role=SpeakerRole(s.role) if s.role else None,
                method=s.method,
                confidence=s.confidence,
                first_start_ms=first_start.get(s.id),
            )
            for s in speakers
        ],
        segments=[
            SegmentOut(
                id=s.id,
                idx=s.idx,
                speaker_id=s.speaker_id,
                start_ms=s.start_ms,
                end_ms=s.end_ms,
                start_char=s.start_char,
                end_char=s.end_char,
                text=s.text,
            )
            for s in segments
        ],
    )


@router.put("/sources/{source_id}/speakers")
def set_speakers(source_id: uuid.UUID, body: SpeakerRoles, auth: AuthDep, db: DbDep) -> SourceOut:
    """Set or swap speaker roles. A swap reprocesses the source from the statement stage."""
    source = _source(db, source_id)
    speakers = list(db.scalars(select(Speaker).where(Speaker.source_id == source.id)))
    if not speakers:
        raise ApiError(409, "no_transcript", "This source has no transcript yet.")
    by_id = {speaker.id: speaker for speaker in speakers}
    if set(body.roles) != set(by_id):
        raise ApiError(422, "invalid_roles", "Give one role for every voice.")
    roles = {by_id[speaker_id].provider_label: role for speaker_id, role in body.roles.items()}
    if not valid_assignment({s.provider_label for s in speakers}, roles):
        raise ApiError(422, "invalid_roles", "Exactly one voice must be yours.")
    unchanged = all(
        s.role == roles[s.provider_label].value and s.method in ("owner", "model", "single")
        for s in speakers
    )
    apply_roles(db, auth.user_id, speakers, roles, "owner", 1.0)
    if source.status == SourceStatus.NEEDS_SPEAKER_CHECK.value:
        queue.enqueue(db, auth.user_id, source.id, Stage.STATEMENTS)
        source.status = STATUS_DURING[Stage.STATEMENTS].value
    elif not unchanged:
        sources.reprocess(db, source, Stage.STATEMENTS)
    log.info("source.speakers_set", source_id=source.id)
    return _out(db, source, with_stages=True)


@router.post("/sources/{source_id}/reprocess")
def reprocess(
    source_id: uuid.UUID, body: ReprocessRequest, db: DbDep, settings: SettingsDep
) -> SourceOut:
    source = _source(db, source_id)
    if body.stage not in REPROCESSABLE:
        raise ApiError(422, "stage_not_reprocessable", "Reprocess from the concepts stage instead.")
    if source.status == SourceStatus.UPLOADED.value:
        raise ApiError(409, "upload_missing", "The file has not been uploaded yet.")
    has_speakers = db.scalars(select(Speaker.id).where(Speaker.source_id == source.id)).first()
    early = (Stage.MEDIA, Stage.TRANSCRIBE, Stage.CLEAN_TURNS, Stage.SEGMENT_TEXT, Stage.IMPORT)
    if body.stage not in early and not has_speakers:
        raise ApiError(409, "no_transcript", "This source has no transcript yet.")
    _choice(settings, source, body.models)
    sources.reprocess(db, source, body.stage)
    log.info("source.reprocess", source_id=source.id, stage=body.stage)
    return _out(db, source, with_stages=True)


@router.delete("/sources/{source_id}", status_code=204)
def delete_source(source_id: uuid.UUID, auth: AuthDep, providers: ProvidersDep) -> None:
    """Retract the source and everything derived from it, then delete its files."""
    with user_session(auth.user_id) as db:
        _source(db, source_id)
        keys = sources.retract(db, source_id)
    for key in keys:
        providers.blobs.delete(key)
    log.info("source.retracted", source_id=source_id, files=len(keys))


class MediaLink(BaseModel):
    url: str
    mime_type: str
    expires_in: int


@router.get("/media/{media_id}/link")
def media_link(
    media_id: uuid.UUID, db: DbDep, providers: ProvidersDep, settings: SettingsDep
) -> MediaLink:
    media = db.get(MediaFile, media_id)
    if media is None:
        raise ApiError(404, "media_not_found", "No such file.")
    ttl = settings.signed_link_ttl_seconds
    return MediaLink(
        url=providers.blobs.signed_download_url(media.storage_key, ttl),
        mime_type=media.mime_type,
        expires_in=ttl,
    )
