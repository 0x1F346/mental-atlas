"""Trials: the same source run with different models, compared, and one kept (D-083)."""

import datetime
import uuid

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.api.deps import DbDep, SettingsDep
from atlas.api.errors import ApiError
from atlas.api.routes.sources import SourceOut, SpendOut, _out, _source, _spend
from atlas.db.models import ProviderCall, Run, Source, Trial
from atlas.logging import get_logger
from atlas.pipeline import models as model_choice
from atlas.pipeline import trials
from atlas.settings import Settings

log = get_logger("atlas.api.trials")
router = APIRouter(tags=["trials"])


class TrialIn(BaseModel):
    # The model per use, such as {"concepts": "claude-opus-5-5"}; the rest are defaults.
    models: dict[str, str] = Field(default_factory=dict)
    label: str | None = Field(default=None, max_length=trials.MAX_LABEL)


class EstimateOut(BaseModel):
    # US dollars, from what the source's last extraction used. Null with nothing to go by.
    cost_usd: float | None
    unpriced_models: list[str] = Field(default_factory=list)


class TrialStageOut(BaseModel):
    stage: str
    status: str
    error: str | None
    model: str | None
    effort: str | None
    duration_ms: int | None
    spend: SpendOut


class TrialCounts(BaseModel):
    statements: int = 0
    statements_by_kind: dict[str, int] = Field(default_factory=dict)
    concepts: int = 0
    concepts_by_type: dict[str, int] = Field(default_factory=dict)
    new_concepts: int = 0
    matched_concepts: int = 0
    relationships: int = 0
    dropped: dict[str, int] = Field(default_factory=dict)


class TrialOut(BaseModel):
    id: uuid.UUID
    source_id: uuid.UUID
    label: str | None
    # queued, running, succeeded, failed, or promoted (its result is now the source's).
    status: str
    error: str | None
    models: dict[str, str]
    created_at: datetime.datetime
    started_at: datetime.datetime | None
    finished_at: datetime.datetime | None
    stages: list[TrialStageOut]
    spend: SpendOut
    counts: TrialCounts


class StatementOut(BaseModel):
    kind: str | None
    text: str | None
    quote: str | None


class ConceptOut(BaseModel):
    type: str | None
    name: str | None
    description: str | None
    is_new: bool


class StatementDiff(BaseModel):
    both: int
    only_first: list[StatementOut]
    only_second: list[StatementOut]


class ConceptDiff(BaseModel):
    both: int
    only_first: list[ConceptOut]
    only_second: list[ConceptOut]


class ComparisonOut(BaseModel):
    first: TrialOut
    second: TrialOut
    statements: StatementDiff
    concepts: ConceptDiff


def _trial(db: Session, trial_id: uuid.UUID) -> Trial:
    trial = db.get(Trial, trial_id)
    if trial is None:
        raise ApiError(404, "trial_not_found", "No such trial.")
    return trial


def _refused(error: trials.TrialRefused) -> ApiError:
    return ApiError(409, error.code, error.message)


def _outs(db: Session, settings: Settings, rows: list[Trial]) -> list[TrialOut]:
    runs = trials.runs_of(db, [row.id for row in rows])
    run_ids = [run.id for group in runs.values() for run in group]
    calls: dict[uuid.UUID, list[ProviderCall]] = {}
    if run_ids:
        for call in db.scalars(select(ProviderCall).where(ProviderCall.run_id.in_(run_ids))):
            assert call.run_id is not None
            calls.setdefault(call.run_id, []).append(call)
    prices = settings.prices

    def stage(run: Run) -> TrialStageOut:
        took = (
            int((run.finished_at - run.started_at).total_seconds() * 1000)
            if run.finished_at
            else None
        )
        return TrialStageOut(
            stage=run.kind,
            status=run.status,
            error=run.error,
            model=run.model,
            effort=run.effort,
            duration_ms=took,
            spend=_spend(calls.get(run.id, []), prices),
        )

    return [
        TrialOut(
            id=row.id,
            source_id=row.source_id,
            label=row.label,
            status=row.status,
            error=row.error,
            models=row.models,
            created_at=row.created_at,
            started_at=row.started_at,
            finished_at=row.finished_at,
            stages=[stage(run) for run in runs[row.id]],
            spend=_spend([c for run in runs[row.id] for c in calls.get(run.id, [])], prices),
            counts=TrialCounts(**trials.counts(runs[row.id])),
        )
        for row in rows
    ]


@router.get("/sources/{source_id}/trials")
def list_trials(source_id: uuid.UUID, db: DbDep, settings: SettingsDep) -> list[TrialOut]:
    source = _source(db, source_id)
    rows = list(
        db.scalars(
            select(Trial).where(Trial.source_id == source.id).order_by(Trial.created_at, Trial.id)
        )
    )
    return _outs(db, settings, rows)


@router.post("/sources/{source_id}/trials/estimate")
def estimate_trial(
    source_id: uuid.UUID, body: TrialIn, db: DbDep, settings: SettingsDep
) -> EstimateOut:
    source = _source(db, source_id)
    try:
        found = trials.estimate(db, settings, source, body.models)
    except model_choice.InvalidChoice as error:
        raise ApiError(422, "model_not_offered", str(error)) from error
    return EstimateOut(cost_usd=found.cost_usd, unpriced_models=found.unpriced)


@router.post("/sources/{source_id}/trials", status_code=201)
def start_trial(source_id: uuid.UUID, body: TrialIn, db: DbDep, settings: SettingsDep) -> TrialOut:
    """Run this source's statements and concepts again with these models. A paid run
    that writes nothing to the atlas."""
    source = _source(db, source_id)
    try:
        trial = trials.start(db, settings, source, body.models, body.label)
    except model_choice.InvalidChoice as error:
        raise ApiError(422, "model_not_offered", str(error)) from error
    except trials.TrialRefused as error:
        raise _refused(error) from error
    log.info("trial.started", source_id=source.id, trial_id=trial.id)
    return _outs(db, settings, [trial])[0]


@router.get("/trials/compare")
def compare_trials(
    first: uuid.UUID, second: uuid.UUID, db: DbDep, settings: SettingsDep
) -> ComparisonOut:
    """What two trials of one source both found, and what only one of them found."""
    a, b = _trial(db, first), _trial(db, second)
    if a.source_id != b.source_id:
        raise ApiError(422, "different_sources", "Compare two trials of the same source.")
    runs = trials.runs_of(db, [a.id, b.id])
    found = trials.compare(runs[a.id], runs[b.id])
    outs = _outs(db, settings, [a, b])
    return ComparisonOut(
        first=outs[0],
        second=outs[1],
        statements=StatementDiff(**found["statements"]),
        concepts=ConceptDiff(**found["concepts"]),
    )


@router.post("/trials/{trial_id}/promote")
def promote_trial(trial_id: uuid.UUID, db: DbDep, settings: SettingsDep) -> SourceOut:
    """Make this trial's result the source's result, in place of extracting again."""
    trial = _trial(db, trial_id)
    source = db.get(Source, trial.source_id)
    assert source is not None
    try:
        trials.promote(db, settings, source, trial)
    except trials.TrialRefused as error:
        raise _refused(error) from error
    log.info("trial.promoted", source_id=source.id, trial_id=trial.id)
    return _out(db, source, with_stages=True)


@router.delete("/trials/{trial_id}", status_code=204)
def delete_trial(trial_id: uuid.UUID, db: DbDep) -> None:
    trial = _trial(db, trial_id)
    trials.remove(db, trial)
    log.info("trial.deleted", trial_id=trial_id)
