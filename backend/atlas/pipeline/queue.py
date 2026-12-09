"""The Postgres-backed job queue: one job per pipeline stage per source, plus item jobs."""

import datetime
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, text, update
from sqlalchemy.orm import Session

from atlas.db.models import Job
from atlas.db.session import anonymous_session
from atlas.pipeline.stages import Stage


@dataclass(frozen=True)
class ClaimedJob:
    job_id: uuid.UUID
    user_id: uuid.UUID


def enqueue(
    session: Session,
    user_id: uuid.UUID,
    source_id: uuid.UUID,
    stage: Stage,
    *,
    delay_seconds: float = 0,
    payload: dict[str, Any] | None = None,
) -> Job:
    job = Job(
        user_id=user_id,
        source_id=source_id,
        stage=stage.value,
        payload=payload or {},
        # The database clock, not this host's: atlas_claim_job compares run_after with now(),
        # and a host clock even a millisecond ahead would hide a new job from the next claim.
        run_after=func.now() + datetime.timedelta(seconds=delay_seconds),
    )
    session.add(job)
    session.flush()
    return job


# A batch of a chat source: the segment range its runs cover (M10).
SEGMENT_FROM = "segment_from"
SEGMENT_TO = "segment_to"


def batch_payload(segment_from: int | None, segment_to: int | None) -> dict[str, Any] | None:
    if segment_from is None or segment_to is None:
        return None
    return {SEGMENT_FROM: segment_from, SEGMENT_TO: segment_to}


ITEM_STAGE = "item"
# The item job that follows a change to a source's date.
REDATE = "redate"
# The item job that follows a source's deletion or reprocessing: the atlas has lost what
# the source gave it, so the page Ljós is given and his questions are written again.
REFRESH = "refresh"
# An item job that reads a photographed journal page into its draft (atlas.journal.pages).
READ_PAGE = "read_page"


def enqueue_item(session: Session, user_id: uuid.UUID, payload: dict[str, Any]) -> Job:
    """Queue an owner's edit, delete, restore, merge or split. It belongs to no source."""
    job = Job(
        user_id=user_id,
        source_id=None,
        stage=ITEM_STAGE,
        payload=payload,
        run_after=func.now(),
    )
    session.add(job)
    session.flush()
    return job


TRIAL_KEY = "trial_id"


def cancel_pending(session: Session, source_id: uuid.UUID, *, trials: bool = False) -> None:
    """Drop queued work for a source, before reprocessing or retracting it.

    A trial's jobs are left alone unless `trials` is set: running the source again does
    not stop a comparison, and retracting the source does.
    """
    pending = [Job.source_id == source_id, Job.status.in_(["queued", "running"])]
    if not trials:
        pending.append(~Job.payload.has_key(TRIAL_KEY))
    session.execute(
        update(Job)
        .where(*pending)
        .values(status="failed", error="cancelled", locked_at=None, locked_by=None)
    )


def cancel_trial(session: Session, trial_id: uuid.UUID) -> None:
    session.execute(
        update(Job)
        .where(
            Job.payload[TRIAL_KEY].astext == str(trial_id),
            Job.status.in_(["queued", "running"]),
        )
        .values(status="failed", error="cancelled", locked_at=None, locked_by=None)
    )


def claim(worker: str, lease_seconds: int, max_attempts: int = 3) -> ClaimedJob | None:
    with anonymous_session() as session:
        row = session.execute(
            text("SELECT job_id, user_id FROM atlas_claim_job(:worker, :lease, :attempts)"),
            {"worker": worker, "lease": lease_seconds, "attempts": max_attempts},
        ).one_or_none()
    return ClaimedJob(job_id=row.job_id, user_id=row.user_id) if row else None


def release(worker: str) -> int:
    with anonymous_session() as session:
        released = session.execute(
            text("SELECT atlas_release_jobs(:worker)"), {"worker": worker}
        ).scalar_one()
    return int(released)
