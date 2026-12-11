"""Runs one claimed job: the life cycle of a `runs` row, retries and stage hand-over.

A stage does all its database work in one transaction. If it fails, nothing it
wrote is kept, so running it again is safe (design rule 7).
"""

import datetime
import tempfile
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from atlas.analysis import runner as analysis
from atlas.calendar import feeds as calendar_feeds
from atlas.companion import brief, curiosity
from atlas.db import atlas_store
from atlas.db.live import with_trials
from atlas.db.models import Job, ProviderCall, Run, Source, Trial
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import VOCABULARY_VERSION, SourceStatus
from atlas.domain.rules import RuleViolation
from atlas.export import work
from atlas.export.errors import Refused
from atlas.insights import runner as insights
from atlas.library import recommend as recommender
from atlas.logging import get_logger
from atlas.pipeline import models, queue
from atlas.pipeline.models import ModelSet
from atlas.pipeline.queue import ITEM_STAGE, READ_PAGE, REDATE, REFRESH, ClaimedJob
from atlas.pipeline.stages import (
    PIPELINE_VERSION,
    STATUS_DURING,
    Defer,
    Next,
    Outcome,
    Stage,
    StageError,
    Wait,
)
from atlas.practices import generate as practice_generator
from atlas.providers import metering
from atlas.providers.base import CalendarFetchFailed, ImageReadFailed, Providers
from atlas.providers.metering import ProviderUse
from atlas.review import edits
from atlas.review.validate import EditRefused
from atlas.schedule import backup, scheduler
from atlas.settings import Settings
from atlas.signals import imports as signal_imports
from atlas.signals.importers import Unreadable

log = get_logger("atlas.pipeline")

HEARTBEAT_SECONDS = 60.0
RETRY_BASE_SECONDS = 5.0


@dataclass
class StageContext:
    session: Session
    user_id: uuid.UUID
    source: Source
    run: Run
    job: Job
    providers: Providers
    settings: Settings
    workdir: Path
    # Set when this run belongs to a trial: it reads the atlas and writes none of it.
    trial: Trial | None = None

    @property
    def models(self) -> ModelSet:
        """The model for each use in this run: the trial's own set, or the source's
        choice over the defaults. A trial never lets another model answer for the one named."""
        if self.trial is not None:
            return models.chosen(self.settings, self.trial.models, fallbacks=False)
        return models.for_source(self.settings, self.source)

    def remember(self, **values: object) -> None:
        """Keep values on the job between deferred attempts of the same stage."""
        self.job.payload = {**self.job.payload, **values}


type Handler = Callable[[StageContext], Outcome]


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def _begin(claimed: ClaimedJob) -> tuple[Stage, uuid.UUID, uuid.UUID] | None:
    """Create the run row for this attempt, or reuse the one a deferred attempt left."""
    with user_session(claimed.user_id) as session:
        job = session.get(Job, claimed.job_id)
        if job is None or job.status != "running" or job.source_id is None:
            return None
        stage = Stage(job.stage)
        run_id = job.payload.get("run_id")
        trial_id = job.payload.get(queue.TRIAL_KEY)
        run = _run(session, uuid.UUID(run_id)) if run_id else None
        if run is None or run.status != "running":
            run = Run(
                user_id=claimed.user_id,
                source_id=job.source_id,
                kind=stage.value,
                pipeline_version=PIPELINE_VERSION,
                schema_version=VOCABULARY_VERSION,
                trial_id=uuid.UUID(trial_id) if trial_id else None,
                segment_from=job.payload.get(queue.SEGMENT_FROM),
                segment_to=job.payload.get(queue.SEGMENT_TO),
            )
            session.add(run)
            session.flush()
            job.payload = {**job.payload, "run_id": str(run.id)}
        if trial_id:
            # A trial leaves its source's status alone.
            session.execute(
                update(Trial)
                .where(Trial.id == uuid.UUID(trial_id), Trial.status == "queued")
                .values(status="running", started_at=func.now())
            )
        else:
            session.execute(
                update(Source)
                .where(Source.id == job.source_id)
                .values(status=STATUS_DURING[stage].value)
            )
        return stage, job.source_id, run.id


def _run(session: Session, run_id: uuid.UUID) -> Run | None:
    """A run by id, whether or not a trial made it."""
    return session.scalars(with_trials(select(Run).where(Run.id == run_id))).first()


def _retract_previous(session: Session, source_id: uuid.UUID, stage: Stage, keep: Run) -> None:
    """Running a stage again first retracts the earlier run for the same key: source,
    stage, pipeline version and, for a batch, its segment range."""
    previous = session.scalars(
        select(Run.id).where(
            Run.source_id == source_id,
            Run.kind == stage.value,
            Run.pipeline_version == PIPELINE_VERSION,
            Run.segment_from.is_not_distinct_from(keep.segment_from),
            Run.segment_to.is_not_distinct_from(keep.segment_to),
            Run.id != keep.id,
            Run.status != "retracted",
        )
    ).all()
    for run_id in previous:
        atlas_store.retract_run(session, run_id)


class Cancelled(Exception):
    """The job was cancelled while its stage ran; everything the stage did is discarded."""


def _finish(ctx: StageContext, stage: Stage, outcome: Outcome) -> None:
    # A reprocess or a retraction may have cancelled this job while the stage ran.
    still_running = ctx.session.scalar(
        select(Job.status).where(Job.id == ctx.job.id).with_for_update()
    )
    if still_running != "running":
        raise Cancelled
    if isinstance(outcome, Defer):
        ctx.job.status = "queued"
        ctx.job.attempts = max(ctx.job.attempts - 1, 0)  # Waiting on a provider is not a failure.
        ctx.job.run_after = func.now() + datetime.timedelta(seconds=outcome.seconds)
        ctx.job.locked_at = ctx.job.locked_by = None
        return
    ctx.run.status = "succeeded"
    ctx.run.finished_at = _now()
    ctx.job.status = "succeeded"
    ctx.job.locked_at = ctx.job.locked_by = None
    ctx.run.usage = outcome.usage or None
    ctx.run.raw_output = outcome.raw_output
    ctx.run.model = outcome.model
    ctx.run.effort = outcome.effort
    ctx.run.prompt_version = outcome.prompt_version
    if ctx.trial is not None:
        # A trial goes from statements to concepts and stops there: nothing is committed,
        # nothing waits for review, and the source's status is not its to change.
        if isinstance(outcome, Next) and outcome.stage is Stage.CONCEPTS:
            queue.enqueue(
                ctx.session,
                ctx.user_id,
                ctx.source.id,
                Stage.CONCEPTS,
                payload={queue.TRIAL_KEY: str(ctx.trial.id)},
            )
        else:
            ctx.trial.status = "succeeded"
            ctx.trial.finished_at = _now()
        return
    if isinstance(outcome, Wait):
        ctx.source.status = outcome.status.value
        return
    if outcome.stage is None:
        ctx.source.status = SourceStatus.READY.value
    else:
        # A batch's next stage works on the same range of segments.
        queue.enqueue(
            ctx.session,
            ctx.user_id,
            ctx.source.id,
            outcome.stage,
            payload=queue.batch_payload(ctx.run.segment_from, ctx.run.segment_to),
        )
        ctx.source.status = STATUS_DURING[outcome.stage].value


def _fail(
    claimed: ClaimedJob, run_id: uuid.UUID | None, code: str, retryable: bool, max_attempts: int
) -> bool:
    """Record a failure. Returns True when the job will be tried again."""
    with user_session(claimed.user_id) as session:
        job = session.get(Job, claimed.job_id, with_for_update=True)
        if job is None or job.status != "running":
            return False  # Cancelled meanwhile; leave it as the canceller set it.
        job.locked_at = job.locked_by = None
        job.error = code
        if retryable and job.attempts < max_attempts:
            job.status = "queued"
            job.run_after = func.now() + datetime.timedelta(
                seconds=RETRY_BASE_SECONDS * 2 ** (job.attempts - 1)
            )
            return True
        job.status = "failed"
        if run_id is None or job.source_id is None:
            return False  # An item job: no run, no source status.
        session.execute(
            update(Run)
            .where(Run.id == run_id)
            .values(status="failed", error=code, finished_at=func.now())
        )
        trial_id = job.payload.get(queue.TRIAL_KEY)
        if trial_id:
            # A failed trial fails itself, never its source.
            session.execute(
                update(Trial)
                .where(Trial.id == uuid.UUID(trial_id))
                .values(status="failed", error=code, finished_at=func.now())
            )
            return False
        session.execute(
            update(Source)
            .where(Source.id == job.source_id)
            .values(status=SourceStatus.FAILED.value)
        )
        return False


def _store_uses(
    user_id: uuid.UUID,
    source_id: uuid.UUID | None,
    run_id: uuid.UUID | None,
    uses: list[ProviderUse],
) -> None:
    """Keep what the job's provider calls used, whether or not the job succeeded.

    Its own transaction, after the stage's has ended: a failed stage rolls back its
    writes but was still paid for.
    """
    if not uses:
        return
    try:
        with user_session(user_id) as session:
            if source_id is not None and session.get(Source, source_id) is None:
                return  # The source was retracted while the stage ran.
            session.add_all(
                ProviderCall(
                    user_id=user_id,
                    source_id=source_id,
                    run_id=run_id,
                    provider=use.provider,
                    model=use.model,
                    purpose=use.purpose,
                    input_tokens=use.input_tokens,
                    output_tokens=use.output_tokens,
                    cache_read_tokens=use.cache_read_tokens,
                    cache_write_tokens=use.cache_write_tokens,
                    audio_ms=use.audio_ms,
                    key_terms=use.key_terms,
                    batch=use.batch,
                )
                for use in uses
            )
    except Exception as error:
        # Losing a cost record must never fail the job it describes.
        log.warning("provider_calls.not_stored", run_id=run_id, count=len(uses), error=error)


class _Heartbeat:
    """Renews the job's lease while a long stage runs, so no other worker claims it."""

    def __init__(self, claimed: ClaimedJob) -> None:
        self._claimed = claimed
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._beat, daemon=True)

    def _beat(self) -> None:
        while not self._stop.wait(HEARTBEAT_SECONDS):
            try:
                with user_session(self._claimed.user_id) as session:
                    session.execute(
                        update(Job)
                        .where(Job.id == self._claimed.job_id, Job.status == "running")
                        .values(locked_at=func.now())
                    )
            except Exception as error:
                # One missed beat must not end the heartbeat; the next one renews the lease.
                log.warning("job.heartbeat_failed", job_id=self._claimed.job_id, error=error)

    def __enter__(self) -> None:
        self._thread.start()

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join(timeout=5)


def _is_item_job(claimed: ClaimedJob) -> bool:
    with user_session(claimed.user_id) as session:
        return session.scalar(select(Job.stage).where(Job.id == claimed.job_id)) == ITEM_STAGE


def run_item_job(claimed: ClaimedJob, providers: Providers, settings: Settings) -> None:
    """An owner's change to one item: applied, logged and recomputed in one transaction."""
    started = _now()
    run_id: uuid.UUID | None = None
    with metering.collecting() as uses:
        action = _action(claimed)
        if action == READ_PAGE:
            _run_page_job(claimed, providers, settings, started)
        elif action in work.ACTIONS:
            _run_export_job(claimed, providers, settings, started)
        elif action == signal_imports.ACTION:
            _run_signal_import_job(claimed, providers, settings, started)
        elif action == calendar_feeds.ACTION:
            _run_calendar_job(claimed, providers, settings, started)
        elif action == practice_generator.ACTION:
            _run_practice_job(claimed, providers, settings, started)
        elif action == recommender.ACTION:
            _run_recommend_job(claimed, providers, settings, started)
        elif action == scheduler.BACKUP_ACTION:
            _run_backup_job(claimed, settings, started)
        elif action == analysis.ACTION:
            run_id = _run_analysis_job(claimed, providers, settings, started)
        elif action == insights.ACTION:
            run_id = _run_insight_job(claimed, providers, settings, started)
        else:
            _run_item_job(claimed, providers, settings, started)
    _store_uses(claimed.user_id, None, run_id, uses)


def _action(claimed: ClaimedJob) -> str | None:
    with user_session(claimed.user_id) as session:
        payload = session.scalar(select(Job.payload).where(Job.id == claimed.job_id)) or {}
    action = payload.get("action")
    return str(action) if action is not None else None


def _run_page_job(
    claimed: ClaimedJob, providers: Providers, settings: Settings, started: datetime.datetime
) -> None:
    """Read a photographed journal page into its draft. It touches no atlas row, so the
    page Ljós is given is not written again."""
    # Imported here: the journal builds on the pipeline, which this module is part of.
    from atlas.journal import pages

    entry_id: uuid.UUID | None = None
    try:
        with user_session(claimed.user_id) as session:
            job = session.get(Job, claimed.job_id, with_for_update=True)
            if job is None or job.status != "running":
                return
            entry_id = uuid.UUID(job.payload["entry_id"])
            pages.read(session, entry_id, providers.blobs, providers.image_reader, settings)
            job.status = "succeeded"
            job.error = None
            job.locked_at = job.locked_by = None
    except Exception as error:
        if isinstance(error, ImageReadFailed):
            code, retryable = error.code, error.retryable
        else:
            code, retryable = "unexpected_error", True
        again = _fail(claimed, None, code, retryable, settings.job_max_attempts)
        if not again and entry_id is not None:
            with user_session(claimed.user_id) as session:
                pages.failed(session, entry_id, code)
        log.error("page.failed", job_id=claimed.job_id, code=code, error=error, will_retry=again)
        return
    elapsed_ms = int((_now() - started).total_seconds() * 1000)
    log.info("page.finished", job_id=claimed.job_id, entry_id=entry_id, duration_ms=elapsed_ms)


def _run_export_job(
    claimed: ClaimedJob, providers: Providers, settings: Settings, started: datetime.datetime
) -> None:
    """Write an export, restore one into an empty space, or delete everything (M19).
    An export reads everything and changes nothing; a restore brings back what was
    derived as it was; after a delete there is nothing to derive from. So none of them
    has the page Ljós is given written again, and none queues any work. All can take
    long: the lease is kept alive."""
    payload: dict[str, object] = {}
    try:
        with (
            _Heartbeat(claimed),
            tempfile.TemporaryDirectory(prefix="atlas-export-") as workdir,
        ):
            with user_session(claimed.user_id) as session:
                job = session.get(Job, claimed.job_id)
                if job is None or job.status != "running":
                    return
                payload = dict(job.payload)
            result = work.run(
                claimed.user_id, claimed.job_id, payload, providers.blobs, Path(workdir)
            )
            with user_session(claimed.user_id) as session:
                job = session.get(Job, claimed.job_id, with_for_update=True)
                if job is not None and job.status == "running":
                    job.payload = {**job.payload, **result}
                    job.status = "succeeded"
                    job.error = None
                    job.locked_at = job.locked_by = None
    except Exception as error:
        if isinstance(error, Refused):
            code, retryable = error.code, False
        else:
            code, retryable = "unexpected_error", True
        again = _fail(claimed, None, code, retryable, settings.job_max_attempts)
        if not again and payload:
            with user_session(claimed.user_id) as session:
                work.failed(session, claimed.user_id, payload, code, providers.blobs)
        log.error("export.failed", job_id=claimed.job_id, code=code, error=error, will_retry=again)
        return
    elapsed_ms = int((_now() - started).total_seconds() * 1000)
    log.info(
        "export.finished",
        job_id=claimed.job_id,
        action=str(payload.get("action", "")),
        duration_ms=elapsed_ms,
    )


def _run_signal_import_job(
    claimed: ClaimedJob, providers: Providers, settings: Settings, started: datetime.datetime
) -> None:
    """Read a file of body signals the owner sent and write its points (M22-T2). It
    touches no atlas row and asks no model, so nothing Ljós is given is written again.
    A health export can be large: the lease is kept alive."""
    payload: dict[str, object] = {}
    try:
        with (
            _Heartbeat(claimed),
            tempfile.TemporaryDirectory(prefix="atlas-signals-") as workdir,
        ):
            with user_session(claimed.user_id) as session:
                job = session.get(Job, claimed.job_id)
                if job is None or job.status != "running":
                    return
                payload = dict(job.payload)
            signal_imports.run(claimed.user_id, payload, providers.blobs, Path(workdir))
            with user_session(claimed.user_id) as session:
                job = session.get(Job, claimed.job_id, with_for_update=True)
                if job is not None and job.status == "running":
                    # The owner's name for a series is not kept on a finished job.
                    job.payload = {k: v for k, v in job.payload.items() if k != "series_name"}
                    job.status = "succeeded"
                    job.error = None
                    job.locked_at = job.locked_by = None
    except Exception as error:
        if isinstance(error, Unreadable):
            code, retryable = error.code, False
        else:
            code, retryable = "unexpected_error", True
        again = _fail(claimed, None, code, retryable, settings.job_max_attempts)
        if not again and payload:
            with user_session(claimed.user_id) as session:
                signal_imports.failed(session, payload, code, providers.blobs)
        log.error(
            "signals.import_failed", job_id=claimed.job_id, code=code, error=error, will_retry=again
        )
        return
    elapsed_ms = int((_now() - started).total_seconds() * 1000)
    log.info("signals.import_finished", job_id=claimed.job_id, duration_ms=elapsed_ms)


def _run_backup_job(claimed: ClaimedJob, settings: Settings, started: datetime.datetime) -> None:
    """The scheduled backup (M28-T5): the same command as `make backup`. It reads and
    writes no row of the atlas, and what the command prints is not logged."""
    try:
        with user_session(claimed.user_id) as session:
            job = session.get(Job, claimed.job_id)
            if job is None or job.status != "running":
                return
        backup.run(settings)
        with user_session(claimed.user_id) as session:
            job = session.get(Job, claimed.job_id, with_for_update=True)
            if job is not None and job.status == "running":
                job.status = "succeeded"
                job.error = None
                job.locked_at = job.locked_by = None
    except Exception as error:
        if isinstance(error, backup.BackupFailed):
            code, retryable = error.code, error.retryable
        else:
            code, retryable = "unexpected_error", False
        again = _fail(claimed, None, code, retryable, settings.job_max_attempts)
        log.error("backup.failed", job_id=claimed.job_id, code=code, will_retry=again)
        return
    elapsed_ms = int((_now() - started).total_seconds() * 1000)
    log.info("backup.finished", job_id=claimed.job_id, duration_ms=elapsed_ms)


def _run_recommend_job(
    claimed: ClaimedJob, providers: Providers, settings: Settings, started: datetime.datetime
) -> None:
    """Propose titles from the atlas as it is now, and keep those the title search
    found (M27-T3). It reads the atlas and writes none of it."""
    run_id: uuid.UUID | None = None
    counts: dict[str, int] = {}
    try:
        with user_session(claimed.user_id) as session:
            job = session.get(Job, claimed.job_id, with_for_update=True)
            if job is None or job.status != "running":
                return
            run = recommender.run(
                session, claimed.user_id, providers.extraction, providers.titles, settings
            )
            run_id, counts = run.id, dict(run.usage or {})
            job.status = "succeeded"
            job.error = None
            job.locked_at = job.locked_by = None
    except Exception as error:
        if isinstance(error, StageError):
            code, retryable = error.code, error.retryable
        else:
            code, retryable = "unexpected_error", True
        again = _fail(claimed, None, code, retryable, settings.job_max_attempts)
        log.error(
            "library.recommend_failed", job_id=claimed.job_id, code=code, error=error,
            will_retry=again,
        )  # fmt: skip
        return
    elapsed_ms = int((_now() - started).total_seconds() * 1000)
    log.info(
        "library.recommend_finished",
        job_id=claimed.job_id,
        run_id=run_id,
        duration_ms=elapsed_ms,
        **counts,
    )


def _run_practice_job(
    claimed: ClaimedJob, providers: Providers, settings: Settings, started: datetime.datetime
) -> None:
    """Write one practice from the atlas as it is now (M24-T3). It reads the atlas and
    writes none of it; what it writes is a draft the owner reads before any use."""
    run_id: uuid.UUID | None = None
    counts: dict[str, int] = {}
    try:
        with user_session(claimed.user_id) as session:
            job = session.get(Job, claimed.job_id, with_for_update=True)
            if job is None or job.status != "running":
                return
            run = practice_generator.run(session, claimed.user_id, providers.extraction, settings)
            run_id, counts = run.id, dict(run.usage or {})
            job.status = "succeeded"
            job.error = None
            job.locked_at = job.locked_by = None
    except Exception as error:
        if isinstance(error, StageError):
            code, retryable = error.code, error.retryable
        else:
            code, retryable = "unexpected_error", True
        again = _fail(claimed, None, code, retryable, settings.job_max_attempts)
        log.error(
            "practice.generate_failed", job_id=claimed.job_id, code=code, error=error,
            will_retry=again,
        )  # fmt: skip
        return
    elapsed_ms = int((_now() - started).total_seconds() * 1000)
    log.info(
        "practice.generate_finished",
        job_id=claimed.job_id,
        run_id=run_id,
        duration_ms=elapsed_ms,
        **counts,
    )


def _run_calendar_job(
    claimed: ClaimedJob, providers: Providers, settings: Settings, started: datetime.datetime
) -> None:
    """Read one of the owner's calendars again (M23-T3): one GET through the fetcher.
    It touches no atlas row and asks no model."""
    payload: dict[str, object] = {}
    try:
        with user_session(claimed.user_id) as session:
            job = session.get(Job, claimed.job_id)
            if job is None or job.status != "running":
                return
            payload = dict(job.payload)
        calendar_feeds.run(claimed.user_id, payload, providers.calendar)
        with user_session(claimed.user_id) as session:
            job = session.get(Job, claimed.job_id, with_for_update=True)
            if job is not None and job.status == "running":
                job.status = "succeeded"
                job.error = None
                job.locked_at = job.locked_by = None
    except Exception as error:
        if isinstance(error, CalendarFetchFailed):
            # A calendar that cannot be reached now may be reachable in a while.
            code, retryable = error.code, error.code == "calendar_not_reachable"
        else:
            code, retryable = "unexpected_error", True
        again = _fail(claimed, None, code, retryable, settings.job_max_attempts)
        if not again and payload:
            with user_session(claimed.user_id) as session:
                calendar_feeds.failed(session, payload, code)
        # The error itself is not logged: it can carry the calendar's address.
        log.error("calendar.fetch_failed", job_id=claimed.job_id, code=code, will_retry=again)
        return
    elapsed_ms = int((_now() - started).total_seconds() * 1000)
    log.info("calendar.fetch_finished", job_id=claimed.job_id, duration_ms=elapsed_ms)


def _run_analysis_job(
    claimed: ClaimedJob, providers: Providers, settings: Settings, started: datetime.datetime
) -> uuid.UUID | None:
    """One kind of analysis over the atlas as it is now (M17). Its output is derived:
    it changes no concept, so nothing Ljós is given is written again. Returns the run
    it made, or None when it failed and left the earlier output in place."""
    kind = ""
    try:
        with user_session(claimed.user_id) as session:
            job = session.get(Job, claimed.job_id, with_for_update=True)
            if job is None or job.status != "running":
                return None
            kind = str(job.payload.get(analysis.KIND_KEY, ""))
            run = analysis.run(session, claimed.user_id, kind, providers, settings)
            run_id, counts = run.id, dict(run.usage or {})
            job.status = "succeeded"
            job.error = None
            job.locked_at = job.locked_by = None
    except Exception as error:
        if isinstance(error, analysis.UnknownAnalysis):
            code, retryable = error.code, False
        elif isinstance(error, StageError):
            code, retryable = error.code, error.retryable
        else:
            code, retryable = "unexpected_error", True
        again = _fail(claimed, None, code, retryable, settings.job_max_attempts)
        log.error(
            "analysis.failed", job_id=claimed.job_id, kind=kind, code=code, error=error,
            will_retry=again,
        )  # fmt: skip
        return None
    elapsed_ms = int((_now() - started).total_seconds() * 1000)
    log.info(
        "analysis.finished",
        job_id=claimed.job_id,
        kind=kind,
        run_id=run_id,
        duration_ms=elapsed_ms,
        **counts,
    )
    return run_id


def _run_insight_job(
    claimed: ClaimedJob, providers: Providers, settings: Settings, started: datetime.datetime
) -> uuid.UUID | None:
    """Write one insight from the atlas as it is now (M20). It reads the atlas and
    writes none of it, so nothing Ljós is given is written again. Returns the run it
    made, or None when it failed or had nothing to write about."""
    kind = ""
    run_id: uuid.UUID | None = None
    counts: dict[str, int] = {}
    try:
        with user_session(claimed.user_id) as session:
            job = session.get(Job, claimed.job_id, with_for_update=True)
            if job is None or job.status != "running":
                return None
            kind = str(job.payload.get(insights.KIND_KEY, ""))
            run = insights.run(session, claimed.user_id, dict(job.payload), providers, settings)
            if run is not None:
                run_id, counts = run.id, dict(run.usage or {})
            job.status = "succeeded"
            job.error = None
            job.locked_at = job.locked_by = None
    except Exception as error:
        if isinstance(error, insights.UnknownInsight):
            code, retryable = error.code, False
        elif isinstance(error, StageError):
            code, retryable = error.code, error.retryable
        else:
            code, retryable = "unexpected_error", True
        again = _fail(claimed, None, code, retryable, settings.job_max_attempts)
        log.error(
            "insight.failed", job_id=claimed.job_id, kind=kind, code=code, error=error,
            will_retry=again,
        )  # fmt: skip
        return None
    elapsed_ms = int((_now() - started).total_seconds() * 1000)
    log.info(
        "insight.finished",
        job_id=claimed.job_id,
        kind=kind,
        run_id=run_id,
        duration_ms=elapsed_ms,
        **counts,
    )
    return run_id


def _run_item_job(
    claimed: ClaimedJob, providers: Providers, settings: Settings, started: datetime.datetime
) -> None:
    try:
        with user_session(claimed.user_id) as session:
            job = session.get(Job, claimed.job_id, with_for_update=True)
            if job is None or job.status != "running":
                return
            if job.payload.get("action") == curiosity.PLAN_ACTION:
                # The owner changed what he may ask about: only the queue is redone.
                open_now = curiosity.plan(session, claimed.user_id, None)
                job.payload = {**job.payload, "open": open_now}
                action, kind = curiosity.PLAN_ACTION, "queue"
            elif job.payload.get("action") == REDATE:
                moved = atlas_store.redate_source(session, uuid.UUID(job.payload["source_id"]))
                job.payload = {**job.payload, "moved": moved}
                action, kind = REDATE, "source"
            elif job.payload.get("action") == REFRESH:
                # Nothing of its own to do: the rebuild below is the job.
                action, kind = REFRESH, "companion"
            elif job.payload.get("action") == edits.PURGE:
                counts = edits.purge(session)
                job.payload = {**job.payload, "purged": counts}
                action, kind = edits.PURGE, "all"
            else:
                request = edits.Request.from_payload(job.payload)
                edits.perform(session, request, providers.embedder)
                action, kind = request.action.value, request.kind.value
            if action != curiosity.PLAN_ACTION:
                # The owner changed the atlas: the page Ljós is given is written again,
                # and so is what he may be curious about.
                brief.rebuild(session, claimed.user_id, None)
                curiosity.plan(session, claimed.user_id, None)
                # ... and what was derived from it is worked out again (M17).
                analysis.enqueue(session, claimed.user_id, settings)
            job.status = "succeeded"
            job.error = None
            job.locked_at = job.locked_by = None
    except Exception as error:
        if isinstance(error, (EditRefused, RuleViolation)):
            code, retryable = error.code, False
        else:
            code, retryable = "unexpected_error", True
        again = _fail(claimed, None, code, retryable, settings.job_max_attempts)
        log.error("item.failed", job_id=claimed.job_id, code=code, error=error, will_retry=again)
        return
    elapsed_ms = int((_now() - started).total_seconds() * 1000)
    log.info(
        "item.finished",
        job_id=claimed.job_id,
        action=action,
        kind=kind,
        duration_ms=elapsed_ms,
    )


def run_job(
    claimed: ClaimedJob, handlers: dict[Stage, Handler], providers: Providers, settings: Settings
) -> None:
    if _is_item_job(claimed):
        run_item_job(claimed, providers, settings)
        return
    begun = _begin(claimed)
    if begun is None:
        return
    stage, source_id, run_id = begun
    with metering.collecting() as uses:
        _run_stage(claimed, handlers, providers, settings, stage, source_id, run_id)
    _store_uses(claimed.user_id, source_id, run_id, uses)


def _run_stage(
    claimed: ClaimedJob,
    handlers: dict[Stage, Handler],
    providers: Providers,
    settings: Settings,
    stage: Stage,
    source_id: uuid.UUID,
    run_id: uuid.UUID,
) -> None:
    started = _now()
    try:
        with (
            _Heartbeat(claimed),
            tempfile.TemporaryDirectory(prefix="atlas-") as workdir,
            user_session(claimed.user_id) as session,
        ):
            job = session.get(Job, claimed.job_id)
            source = session.get(Source, source_id)
            run = _run(session, run_id)
            if job is None or source is None or run is None:
                return
            trial = session.get(Trial, run.trial_id) if run.trial_id else None
            if trial is None:
                _retract_previous(session, source_id, stage, keep=run)
            ctx = StageContext(
                session,
                claimed.user_id,
                source,
                run,
                job,
                providers,
                settings,
                Path(workdir),
                trial,
            )
            # Imported here: the bulk module builds on this one.
            from atlas.pipeline import bulk

            if bulk.applies(source, stage, trial):
                outcome = bulk.run(ctx, handlers[stage])
            else:
                outcome = handlers[stage](ctx)
            _finish(ctx, stage, outcome)
    except Cancelled:
        log.info("stage.cancelled", stage=stage, source_id=source_id, run_id=run_id)
        return
    except Exception as error:
        if isinstance(error, StageError):
            code, retryable = error.code, error.retryable
        elif isinstance(error, RuleViolation):
            code, retryable = error.code, False
        else:
            code, retryable = "unexpected_error", True
        again = _fail(claimed, run_id, code, retryable, settings.job_max_attempts)
        log.error(
            "stage.failed",
            stage=stage,
            source_id=source_id,
            run_id=run_id,
            code=code,
            error=error,
            will_retry=again,
        )
        return
    elapsed_ms = int((_now() - started).total_seconds() * 1000)
    log.info(
        "stage.finished",
        stage=stage,
        source_id=source_id,
        run_id=run_id,
        outcome=type(outcome).__name__.lower(),
        duration_ms=elapsed_ms,
    )


def work_once(handlers: dict[Stage, Handler], providers: Providers, settings: Settings) -> bool:
    """Claim and run one job. Returns False when the queue is empty."""
    claimed = queue.claim(
        settings.worker_name, settings.job_lease_seconds, settings.job_max_attempts
    )
    if claimed is None:
        return False
    run_job(claimed, handlers, providers, settings)
    return True


def drain(
    handlers: dict[Stage, Handler], providers: Providers, settings: Settings, limit: int = 100
) -> int:
    """Run jobs until none is ready. Used by tests and by the evaluation harness."""
    done = 0
    while done < limit and work_once(handlers, providers, settings):
        done += 1
    return done
