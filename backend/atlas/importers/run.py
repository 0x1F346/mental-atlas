"""Turns what an importer yields into sources. Idempotent: the same file or the same
words a second time are a duplicate and make nothing new."""

import datetime
import hashlib
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from atlas.db.session import user_session
from atlas.importers.base import Item, Skipped
from atlas.logging import get_logger
from atlas.pipeline import bulk, sources
from atlas.pipeline.sources import DuplicateSource
from atlas.providers.base import BlobStore

log = get_logger("atlas.importers")

# Where a source keeps which importer brought it in and from where, in `sources.metadata`.
METADATA_KEY = "import"
NO_TYPE = "unknown_type"
OUTSIDE = "outside_the_dates"


@dataclass
class Report:
    created: list[uuid.UUID] = field(default_factory=list)
    duplicates: int = 0
    # Left out by the owner's own choice of dates or title.
    filtered: int = 0
    skipped: list[Skipped] = field(default_factory=list)
    first: datetime.datetime | None = None
    last: datetime.datetime | None = None


@dataclass(frozen=True)
class Choice:
    """Which of an archive's items the owner wants."""

    since: datetime.date | None = None
    until: datetime.date | None = None
    # Only items whose title holds these words, whatever their case.
    title: str | None = None

    def takes(self, item: Item) -> bool:
        day = item.occurred_at.date()
        if self.since is not None and day < self.since:
            return False
        if self.until is not None and day > self.until:
            return False
        return self.title is None or self.title.lower() in item.title.lower()


def file_hash(path: Path) -> tuple[str, int]:
    digest, size = hashlib.sha256(), 0
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _create(
    user_id: uuid.UUID, blobs: BlobStore, item: Item, importer: str, in_bulk: bool
) -> uuid.UUID:
    with user_session(user_id) as session:
        if item.text is not None:
            source = sources.create_text_source(
                session,
                user_id,
                blobs,
                kind=item.kind,
                title=item.title,
                occurred_at=item.occurred_at,
                text=item.text,
            )
        else:
            assert item.file is not None and item.content_type is not None
            sha256, size = file_hash(item.file)
            existing = sources.find_duplicate(session, sha256)
            if existing is not None:
                raise DuplicateSource(existing)
            source, media = sources.create_source(
                session,
                user_id,
                kind=item.kind,
                title=item.title,
                occurred_at=item.occurred_at,
                expected_names=[],
                mime_type=item.content_type,
            )
            sources.set_voices(source, item.voices)
            media.sha256, media.bytes = sha256, size
            blobs.upload_from(item.file, media.storage_key, item.content_type)
            sources.start(session, source)
        source.metadata_ = {
            **source.metadata_,
            METADATA_KEY: {"importer": importer, "key": item.key},
        }
        bulk.mark(source, in_bulk)
        return source.id


def import_items(
    user_id: uuid.UUID,
    blobs: BlobStore,
    items: Iterable[Item | Skipped],
    *,
    importer: str,
    in_bulk: bool = True,
    choice: Choice | None = None,
    dry_run: bool = False,
) -> Report:
    """Make a source of every item, each in its own transaction, so that one that fails
    does not undo the ones before it. With `dry_run` nothing is stored or sent."""
    report = Report()
    choice = choice or Choice()
    for item in items:
        if isinstance(item, Skipped):
            report.skipped.append(item)
            continue
        if not choice.takes(item):
            report.filtered += 1
            continue
        if item.text is None and not item.content_type:
            report.skipped.append(Skipped(item.key, NO_TYPE))
            continue
        report.first = min(report.first or item.occurred_at, item.occurred_at)
        report.last = max(report.last or item.occurred_at, item.occurred_at)
        if dry_run:
            report.created.append(uuid.UUID(int=0))
            continue
        try:
            report.created.append(_create(user_id, blobs, item, importer, in_bulk))
        except DuplicateSource:
            report.duplicates += 1
    # Ids and counts only: never a title, a file's name or a word of its text.
    log.info(
        "import.finished",
        importer=importer,
        created=0 if dry_run else len(report.created),
        duplicates=report.duplicates,
        skipped=len(report.skipped),
        filtered=report.filtered,
        dry_run=dry_run,
        bulk=in_bulk,
    )
    return report
