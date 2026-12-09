"""The analysis job runner (M17-T1).

Jobs are queued after every commit and after every change the owner makes, one job
for each kind of analysis. A job is an item job: it belongs to no source. Several
commits in a row leave one waiting job of a kind, not one each.

One run of a kind:

1. takes a lock, so two workers never write the same kind for one user at once;
2. opens a `runs` row of kind `analysis.<kind>`, with no source;
3. reads the live graph, with its evidence, through `GraphStore`;
4. lets the job write its output under that run and remove what the run before wrote;
5. removes the earlier runs of the kind. One run of a kind is kept: the one whose
   output is stored.

All of it is one transaction. A run that fails leaves the earlier output in place.
"""

import datetime
import uuid

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from atlas.analysis.base import AnalysisContext
from atlas.analysis.kinds import KINDS
from atlas.db.models import Job, Run
from atlas.domain.generated.vocabulary import VOCABULARY_VERSION
from atlas.graph.store import load_graph
from atlas.pipeline import queue
from atlas.providers.base import Providers
from atlas.settings import Settings

# The item job that runs one kind of analysis.
ACTION = "analyse"
KIND_KEY = "kind"
RUN_PREFIX = "analysis."
# Raise when a job's behaviour changes in a way that should replace earlier output.
ANALYSIS_VERSION = 1


class UnknownAnalysis(Exception):
    """The job names a kind of analysis there is not. `code` is safe to log."""

    code = "analysis_unknown"


def run_kind(kind: str) -> str:
    return f"{RUN_PREFIX}{kind}"


def enqueue(session: Session, user_id: uuid.UUID, settings: Settings) -> int:
    """Queue every analysis job that has none waiting. Returns how many were queued."""
    if not settings.analysis_jobs:
        return 0
    waiting = set(
        session.scalars(
            select(Job.payload[KIND_KEY].astext).where(
                Job.stage == queue.ITEM_STAGE,
                Job.status == "queued",
                Job.payload["action"].astext == ACTION,
            )
        )
    )
    queued = 0
    for kind in KINDS:
        if kind not in waiting:
            queue.enqueue_item(session, user_id, {"action": ACTION, KIND_KEY: kind})
            queued += 1
    return queued


def run(
    session: Session, user_id: uuid.UUID, kind: str, providers: Providers, settings: Settings
) -> Run:
    """Run one kind of analysis over the atlas as it is now. Worker only."""
    job = KINDS.get(kind)
    if job is None:
        raise UnknownAnalysis(kind)
    # Held until the transaction ends. A second worker waits, then replaces this output.
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"{user_id}:{run_kind(kind)}"},
    )
    earlier = list(session.scalars(select(Run.id).where(Run.kind == run_kind(kind))))
    this = Run(
        user_id=user_id,
        source_id=None,
        kind=run_kind(kind),
        pipeline_version=ANALYSIS_VERSION,
        schema_version=VOCABULARY_VERSION,
    )
    session.add(this)
    session.flush()
    result = job(
        AnalysisContext(
            session=session,
            user_id=user_id,
            run=this,
            graph=load_graph(session, with_evidence=True),
            providers=providers,
            settings=settings,
        )
    )
    session.flush()
    if earlier:
        session.execute(delete(Run).where(Run.id.in_(earlier)))
    this.status = "succeeded"
    this.finished_at = session.scalar(select(func.now())) or datetime.datetime.now(datetime.UTC)
    this.usage = result.counts or None
    this.model = result.model
    this.prompt_version = result.prompt_version
    this.raw_output = result.raw_output
    session.flush()
    return this
