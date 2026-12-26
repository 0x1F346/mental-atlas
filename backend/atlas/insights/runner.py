"""The insight job runner (M20-T3).

An insight job is an item job: it belongs to no source's pipeline, though a session's
summary is about one source. One run:

1. takes a lock, so two workers never write the same insight at once;
2. opens a `runs` row of kind `insight.<kind>`;
3. writes the insight under that run, from live rows only;
4. removes the insight it replaces, with the run that wrote it.

All of it is one transaction. A run that fails leaves the earlier insight in place.
"""

import datetime
import uuid
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from atlas.db.models import Insight, Job, Run, Source, TherapyAppointment
from atlas.domain.generated.vocabulary import VOCABULARY_VERSION
from atlas.graph.store import load_graph
from atlas.insights import body, brief, review, summary
from atlas.pipeline import queue
from atlas.providers.base import Providers
from atlas.questions import ask
from atlas.settings import Settings
from atlas.therapy import proposals

# The item job that writes one insight.
ACTION = "insight"
KIND_KEY = "kind"
SOURCE_KEY = "source_id"
APPOINTMENT_KEY = "appointment_id"
RUN_PREFIX = "insight."
# Raise when a job's behaviour changes in a way that should replace earlier output.
INSIGHT_VERSION = 1


class UnknownInsight(Exception):
    """The job names a kind of insight there is not. `code` is safe to log."""

    code = "insight_unknown"


def run_kind(kind: str) -> str:
    return f"{RUN_PREFIX}{kind}"


def _jobs(kind: str, subject: tuple[str, uuid.UUID], statuses: tuple[str, ...]) -> Any:
    key, subject_id = subject
    return select(Job.id).where(
        Job.stage == queue.ITEM_STAGE,
        Job.status.in_(statuses),
        Job.payload["action"].astext == ACTION,
        Job.payload[KIND_KEY].astext == kind,
        Job.payload[key].astext == str(subject_id),
    )


def pending(session: Session, kind: str, subject: tuple[str, uuid.UUID]) -> bool:
    """Whether a job for this insight is waiting or being worked on."""
    return session.scalar(_jobs(kind, subject, ("queued", "running")).limit(1)) is not None


def enqueue_summary(
    session: Session, user_id: uuid.UUID, source: Source, settings: Settings, *, asked: bool = False
) -> bool:
    """Queue the summary of a therapy session, unless one is already waiting. After a
    commit it is queued only while insight jobs are switched on; the owner asking for
    it queues it either way. Returns whether a job was queued."""
    if not summary.is_session(source) or not (asked or settings.insight_jobs):
        return False
    subject = (SOURCE_KEY, source.id)
    if session.scalar(_jobs(summary.KIND, subject, ("queued",)).limit(1)) is not None:
        return False
    queue.enqueue_item(
        session, user_id, {"action": ACTION, KIND_KEY: summary.KIND, SOURCE_KEY: str(source.id)}
    )
    return True


def enqueue_proposals(
    session: Session, user_id: uuid.UUID, source: Source, settings: Settings
) -> bool:
    """Queue the homework proposals of a therapy session, unless that is already
    waiting or insight jobs are switched off. Returns whether a job was queued."""
    if not summary.is_session(source) or not settings.insight_jobs:
        return False
    subject = (SOURCE_KEY, source.id)
    if session.scalar(_jobs(proposals.KIND, subject, ("queued",)).limit(1)) is not None:
        return False
    queue.enqueue_item(
        session, user_id, {"action": ACTION, KIND_KEY: proposals.KIND, SOURCE_KEY: str(source.id)}
    )
    return True


def enqueue_questions(
    session: Session, user_id: uuid.UUID, source: Source, settings: Settings
) -> bool:
    """Queue the questions about a source (D-148), unless that is already waiting or
    insight jobs are switched off. Returns whether a job was queued."""
    if not ask.is_asked_about(source) or not settings.insight_jobs:
        return False
    subject = (SOURCE_KEY, source.id)
    if session.scalar(_jobs(ask.KIND, subject, ("queued",)).limit(1)) is not None:
        return False
    queue.enqueue_item(
        session, user_id, {"action": ACTION, KIND_KEY: ask.KIND, SOURCE_KEY: str(source.id)}
    )
    return True


def enqueue_brief(session: Session, user_id: uuid.UUID, appointment_id: uuid.UUID) -> bool:
    """Queue the brief for one appointment, unless one is already waiting. Returns
    whether a job was queued."""
    subject = (APPOINTMENT_KEY, appointment_id)
    if session.scalar(_jobs(brief.KIND, subject, ("queued",)).limit(1)) is not None:
        return False
    queue.enqueue_item(
        session,
        user_id,
        {"action": ACTION, KIND_KEY: brief.KIND, APPOINTMENT_KEY: str(appointment_id)},
    )
    return True


def review_pending(session: Session, kind: str | None = None) -> bool:
    """Whether a review is waiting to be built or being built."""
    kinds = (kind,) if kind else review.KINDS
    return (
        session.scalar(
            select(Job.id)
            .where(
                Job.stage == queue.ITEM_STAGE,
                Job.status.in_(("queued", "running")),
                Job.payload["action"].astext == ACTION,
                Job.payload[KIND_KEY].astext.in_(kinds),
            )
            .limit(1)
        )
        is not None
    )


def enqueue_review(session: Session, user_id: uuid.UUID, kind: str) -> bool:
    """Queue a weekly or monthly review, unless one of that kind is already on its
    way. Returns whether a job was queued."""
    if kind not in review.KINDS:
        raise UnknownInsight(kind)
    if review_pending(session, kind):
        return False
    queue.enqueue_item(session, user_id, {"action": ACTION, KIND_KEY: kind})
    return True


def _lock(session: Session, user_id: uuid.UUID, key: str) -> None:
    # Held until the transaction ends. A second worker waits, then replaces this output.
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"{user_id}:{key}"},
    )


def _open(session: Session, user_id: uuid.UUID, kind: str) -> Run:
    run = Run(
        user_id=user_id,
        source_id=None,
        kind=run_kind(kind),
        pipeline_version=INSIGHT_VERSION,
        schema_version=VOCABULARY_VERSION,
    )
    session.add(run)
    session.flush()
    return run


def _open_for(session: Session, user_id: uuid.UUID, kind: str, source_id: uuid.UUID) -> Run:
    """Open the one run of this kind that is kept for a source: the latest. For kinds
    that write no insight, so the run itself says which source it was for."""
    _lock(session, user_id, f"{run_kind(kind)}:{source_id}")
    session.execute(
        delete(Run).where(
            Run.kind == run_kind(kind), Run.raw_output[SOURCE_KEY].astext == str(source_id)
        )
    )
    this = _open(session, user_id, kind)
    this.raw_output = {SOURCE_KEY: str(source_id)}
    return this


def _close(session: Session, run: Run, counts: dict[str, int]) -> Run:
    run.status = "succeeded"
    run.finished_at = session.scalar(select(func.now())) or datetime.datetime.now(datetime.UTC)
    run.usage = counts or None
    session.flush()
    return run


def _replace(session: Session, earlier: list[Insight]) -> None:
    """Remove the insights a run replaces, each with the run that wrote it."""
    runs = [insight.run_id for insight in earlier]
    if runs:
        # The insight goes with its run.
        session.execute(delete(Run).where(Run.id.in_(runs)))
        session.flush()
        session.expire_all()


def run(
    session: Session,
    user_id: uuid.UUID,
    payload: dict[str, Any],
    providers: Providers,
    settings: Settings,
) -> Run | None:
    """Write one insight from the atlas as it is now. Worker only. Returns the run, or
    None when what the insight is about is no longer there."""
    kind = str(payload.get(KIND_KEY, ""))
    if kind == summary.KIND:
        return _summarise(session, user_id, uuid.UUID(payload[SOURCE_KEY]), providers, settings)
    if kind == proposals.KIND:
        return _propose(session, user_id, uuid.UUID(payload[SOURCE_KEY]), providers, settings)
    if kind == ask.KIND:
        return _ask(session, user_id, uuid.UUID(payload[SOURCE_KEY]), providers, settings)
    if kind == brief.KIND:
        return _brief(session, user_id, uuid.UUID(payload[APPOINTMENT_KEY]))
    if kind in review.KINDS:
        return _review(session, user_id, kind)
    raise UnknownInsight(kind)


def _summarise(
    session: Session,
    user_id: uuid.UUID,
    source_id: uuid.UUID,
    providers: Providers,
    settings: Settings,
) -> Run | None:
    source = session.get(Source, source_id)
    if source is None or not summary.is_session(source):
        return None
    _lock(session, user_id, f"{run_kind(summary.KIND)}:{source_id}")
    this = _open(session, user_id, summary.KIND)
    written = summary.write(session, source, providers.extraction, settings)
    earlier = list(
        session.scalars(
            select(Insight).where(Insight.kind == summary.KIND, Insight.source_id == source_id)
        )
    )
    _replace(session, earlier)
    stored = body.store(
        session,
        user_id,
        this,
        summary.KIND,
        written.paragraphs,
        source_id=source_id,
        period_from=source.occurred_at,
        period_to=source.occurred_at,
    )
    this.model = written.model
    this.prompt_version = summary.version() if written.model else None
    return _close(
        session,
        this,
        {
            "paragraphs": len(written.paragraphs),
            "dropped": len(written.dropped),
            "stored": int(stored is not None),
            "replaced": len(earlier),
        },
    )


def _brief(session: Session, user_id: uuid.UUID, appointment_id: uuid.UUID) -> Run | None:
    """Build the brief for one appointment from the atlas as it is now. No model is
    called. The owner's own version of the brief is not touched."""
    appointment = session.get(TherapyAppointment, appointment_id)
    if appointment is None:
        return None
    _lock(session, user_id, f"{run_kind(brief.KIND)}:{appointment_id}")
    this = _open(session, user_id, brief.KIND)
    now = session.scalar(select(func.now())) or datetime.datetime.now(datetime.UTC)
    span, paragraphs = brief.build(session, load_graph(session), appointment, now)
    earlier = list(
        session.scalars(select(Insight).where(Insight.id == appointment.brief_insight_id))
    )
    _replace(session, earlier)
    stored = body.store(
        session,
        user_id,
        this,
        brief.KIND,
        paragraphs,
        period_from=span.start,
        period_to=span.end,
    )
    appointment.brief_insight_id = stored.id if stored is not None else None
    appointment.brief_built_at = now
    session.flush()
    return _close(
        session,
        this,
        {
            "paragraphs": len(paragraphs),
            "stored": int(stored is not None),
            "replaced": len(earlier),
        },
    )


def _propose(
    session: Session,
    user_id: uuid.UUID,
    source_id: uuid.UUID,
    providers: Providers,
    settings: Settings,
) -> Run | None:
    """Propose homework from one session. The proposals are no insight: they are rows
    of the owner's homework list, waiting for the owner."""
    source = session.get(Source, source_id)
    if source is None or not summary.is_session(source):
        return None
    this = _open_for(session, user_id, proposals.KIND, source_id)
    made = proposals.propose(session, user_id, source, providers.extraction, settings)
    this.model = made.model
    this.prompt_version = proposals.version() if made.model else None
    return _close(
        session,
        this,
        {
            "intentions": made.intentions,
            "suggestions": made.suggestions,
            "dropped": len(made.dropped),
            "removed": made.removed,
        },
    )


def _ask(
    session: Session,
    user_id: uuid.UUID,
    source_id: uuid.UUID,
    providers: Providers,
    settings: Settings,
) -> Run | None:
    """Write the questions about one source (D-148). They are no insight: they are rows
    of their own, waiting for the owner."""
    source = session.get(Source, source_id)
    if source is None or not ask.is_asked_about(source):
        return None
    this = _open_for(session, user_id, ask.KIND, source_id)
    asked = ask.ask(session, user_id, source, this, providers.extraction, settings)
    this.model = asked.model
    this.prompt_version = ask.version() if asked.model else None
    return _close(session, this, {"questions": asked.kept, "dropped": len(asked.dropped)})


def _review(session: Session, user_id: uuid.UUID, kind: str) -> Run:
    """Build the weekly or monthly review of the period that ends now, from the atlas
    as it is. No model is called. A review built again on the same day replaces that
    day's; earlier reviews stay. With nothing in the period no review is stored."""
    _lock(session, user_id, run_kind(kind))
    this = _open(session, user_id, kind)
    now = session.scalar(select(func.now())) or datetime.datetime.now(datetime.UTC)
    span, paragraphs = review.build(session, load_graph(session), kind, now)
    day = now.astimezone(datetime.UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    earlier = list(
        session.scalars(select(Insight).where(Insight.kind == kind, Insight.period_to >= day))
    )
    _replace(session, earlier)
    stored = body.store(
        session, user_id, this, kind, paragraphs, period_from=span.start, period_to=span.end
    )
    return _close(
        session,
        this,
        {
            "paragraphs": len(paragraphs),
            "stored": int(stored is not None),
            "replaced": len(earlier),
        },
    )
