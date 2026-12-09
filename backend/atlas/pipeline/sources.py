"""Source operations shared by the API, the tests and the evaluation harness."""

import hashlib
import uuid
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from atlas.db import atlas_store
from atlas.db.ids import new_id
from atlas.db.models import Conversation, MediaFile, Run, Source
from atlas.domain.generated.vocabulary import SourceKind, SourceStatus
from atlas.pipeline import queue
from atlas.pipeline.ingest import MAX_VOICES, TEST_DATA_MIME, VOICES_KEY
from atlas.pipeline.stages import EXTRACTION_STAGES, PIPELINE_VERSION, STATUS_DURING, Stage
from atlas.providers.base import BlobStore

TEXT_MIME = "text/plain; charset=utf-8"

# Pipeline order. A text source takes SEGMENT_TEXT in place of MEDIA's audio and TRANSCRIBE.
STAGE_ORDER: tuple[Stage, ...] = (
    Stage.MEDIA,
    Stage.TRANSCRIBE,
    Stage.CLEAN_TURNS,
    Stage.SEGMENT_TEXT,
    Stage.IMPORT,
    Stage.SPEAKERS,
    Stage.STATEMENTS,
    Stage.CONCEPTS,
    Stage.COMMIT,
    Stage.EMBED,
    Stage.PLACE,
)


def set_voices(source: Source, voices: int | None) -> None:
    """Say how many voices a recording has. None leaves it to the source's kind."""
    metadata = {k: v for k, v in source.metadata_.items() if k != VOICES_KEY}
    if voices is not None:
        if not 1 <= voices <= MAX_VOICES:
            raise ValueError("a recording has one to three voices")
        metadata[VOICES_KEY] = voices
    source.metadata_ = metadata


class DuplicateSource(Exception):
    def __init__(self, existing_source_id: uuid.UUID) -> None:
        super().__init__("duplicate_source")
        self.existing_source_id = existing_source_id


def original_key(user_id: uuid.UUID, source_id: uuid.UUID) -> str:
    return f"media/{user_id}/{source_id}/original"


def find_duplicate(
    session: Session, sha256: str, exclude: uuid.UUID | None = None
) -> uuid.UUID | None:
    query = select(MediaFile.source_id).where(
        MediaFile.role == "original", MediaFile.sha256 == sha256
    )
    if exclude is not None:
        query = query.where(MediaFile.source_id != exclude)
    return session.scalars(query).first()


def create_source(
    session: Session,
    user_id: uuid.UUID,
    *,
    kind: SourceKind,
    title: str,
    occurred_at: object,
    expected_names: list[str],
    mime_type: str,
) -> tuple[Source, MediaFile]:
    source = Source(
        id=new_id(),
        user_id=user_id,
        kind=kind.value,
        title=title,
        occurred_at=occurred_at,
        metadata_={"expected_names": expected_names} if expected_names else {},
    )
    session.add(source)
    session.flush()
    media = MediaFile(
        user_id=user_id,
        source_id=source.id,
        storage_key=original_key(user_id, source.id),
        mime_type=mime_type,
        role="original",
    )
    session.add(media)
    session.flush()
    return source, media


def create_text_source(
    session: Session,
    user_id: uuid.UUID,
    blobs: BlobStore,
    *,
    kind: SourceKind,
    title: str,
    occurred_at: object,
    text: str,
    expected_names: list[str] | None = None,
    unique: bool = True,
) -> Source:
    """Store pasted text as the source's original file and queue processing.

    With `unique` off the text may repeat an earlier source's: the same few words on
    two check-ins are two notes, not one upload made twice. No hash is kept for it."""
    data = text.encode("utf-8")
    sha256 = hashlib.sha256(data).hexdigest() if unique else None
    existing = find_duplicate(session, sha256) if sha256 else None
    if existing is not None:
        raise DuplicateSource(existing)
    source, media = create_source(
        session,
        user_id,
        kind=kind,
        title=title,
        occurred_at=occurred_at,
        expected_names=expected_names or [],
        mime_type=TEXT_MIME,
    )
    media.sha256, media.bytes = sha256, len(data)
    blobs.put(media.storage_key, data, TEXT_MIME)
    start(session, source)
    return source


def complete_upload(session: Session, source: Source, blobs: BlobStore, workdir: Path) -> None:
    """Confirm an uploaded file: record its hash and size, refuse a duplicate, queue processing."""
    media = session.scalars(
        select(MediaFile).where(MediaFile.source_id == source.id, MediaFile.role == "original")
    ).one()
    info = blobs.head(media.storage_key)
    if info is None:
        raise FileNotFoundError(media.storage_key)
    local = workdir / "upload"
    blobs.download_to(media.storage_key, local)
    digest = hashlib.sha256()
    with local.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    sha256 = digest.hexdigest()
    existing = find_duplicate(session, sha256, exclude=source.id)
    if existing is not None:
        raise DuplicateSource(existing)
    media.sha256, media.bytes = sha256, info.bytes
    start(session, source)


def is_test_data(source: Source) -> bool:
    return source.kind == SourceKind.TEST_DATA.value


def create_test_data_source(
    session: Session,
    user_id: uuid.UUID,
    blobs: BlobStore,
    *,
    title: str,
    occurred_at: object,
    payload: bytes,
) -> Source:
    """Store a validated test-data blob as the source's original file and queue the import."""
    sha256 = hashlib.sha256(payload).hexdigest()
    existing = find_duplicate(session, sha256)
    if existing is not None:
        raise DuplicateSource(existing)
    source, media = create_source(
        session,
        user_id,
        kind=SourceKind.TEST_DATA,
        title=title,
        occurred_at=occurred_at,
        expected_names=[],
        mime_type=TEST_DATA_MIME,
    )
    media.sha256, media.bytes = sha256, len(payload)
    blobs.put(media.storage_key, payload, TEST_DATA_MIME)
    start(session, source)
    return source


def start(session: Session, source: Source) -> None:
    queue.enqueue(session, source.user_id, source.id, Stage.MEDIA)
    source.status = STATUS_DURING[Stage.MEDIA].value


def reprocess(session: Session, source: Source, stage: Stage, *, force: bool = False) -> None:
    """Run the pipeline again from `stage`: retract that stage and every later one first."""
    # Test data has no transcript to extract from: its concepts come from the import stage.
    if stage in (Stage.SPEAKERS, Stage.STATEMENTS, Stage.CONCEPTS) and is_test_data(source):
        stage = Stage.IMPORT
    if source.kind == SourceKind.CHAT.value:
        # A conversation has no media and no speaker check: whatever stage is named, all
        # of its batches are retracted and one batch over every segment is made.
        queue.cancel_pending(session, source.id)
        runs = session.scalars(
            select(Run.id)
            .where(
                Run.source_id == source.id,
                Run.kind.in_([Stage.CHAT.value, *(s.value for s in EXTRACTION_STAGES)]),
                Run.status != "retracted",
            )
            .order_by(Run.started_at.desc(), Run.id.desc())
        ).all()
        for run_id in runs:
            atlas_store.retract_run(session, run_id)
        queue.enqueue(session, source.user_id, source.id, Stage.CHAT)
        source.status = STATUS_DURING[Stage.CHAT].value
        _refresh_companion(session, source.user_id)
        return
    queue.cancel_pending(session, source.id)
    later = STAGE_ORDER[STAGE_ORDER.index(stage) :]
    runs = session.scalars(
        select(Run.id)
        .where(
            Run.source_id == source.id,
            Run.kind.in_([s.value for s in later]),
            Run.status != "retracted",
        )
        .order_by(Run.started_at.desc(), Run.id.desc())
    ).all()
    for run_id in runs:
        atlas_store.retract_run(session, run_id)
    queue.enqueue(
        session, source.user_id, source.id, stage, payload={"force": True} if force else None
    )
    source.status = STATUS_DURING[stage].value
    _refresh_companion(session, source.user_id)


def _refresh_companion(session: Session, user_id: uuid.UUID) -> None:
    """Have the worker write Ljós's standing page and his questions again.

    What a source gave the atlas has just been taken out. Until the next commit, which
    under review may be days away or never, the page would go on naming it, with the
    status it had.
    """
    queue.enqueue_item(session, user_id, {"action": queue.REFRESH})


def retract(session: Session, source_id: uuid.UUID) -> list[str]:
    """Retract a source and everything derived from it. Returns storage keys to delete."""
    source = session.get(Source, source_id)
    user_id = source.user_id if source is not None else None
    queue.cancel_pending(session, source_id, trials=True)
    # A conversation goes with its source: it ends here and is never batched again,
    # or its owner turns would come back as a new source (the turns themselves stay).
    session.execute(
        update(Conversation)
        .where(Conversation.source_id == source_id)
        .values(retracted_at=func.now(), ended_at=func.coalesce(Conversation.ended_at, func.now()))
    )
    keys = atlas_store.retract_source(session, source_id).storage_keys
    if user_id is not None:
        _refresh_companion(session, user_id)
        # Files a stage may have written without yet recording them in the database.
        prefix = f"{user_id}/{source_id}"
        keys += [f"media/{prefix}/original", f"media/{prefix}/audio.m4a"]
        keys += [f"raw/{prefix}/transcript-v{PIPELINE_VERSION}.json"]
    return list(dict.fromkeys(keys))


def is_settled(source: Source) -> bool:
    return source.status in (
        SourceStatus.READY.value,
        SourceStatus.FAILED.value,
        SourceStatus.NEEDS_SPEAKER_CHECK.value,
        SourceStatus.NEEDS_REVIEW.value,
    )
