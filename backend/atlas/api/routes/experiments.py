"""Experiments (plan v2 section 9.9): something the owner is trying for a while.

Nothing here asks a model anything or says whether an experiment worked. Its words
are the owner's and are never logged.
"""

import datetime
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.api.routes.map import NodeSummary, summary_of
from atlas.db.models import Experiment
from atlas.experiments import library
from atlas.experiments.errors import ExperimentError
from atlas.graph.store import GraphStore, load_graph
from atlas.logging import get_logger
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers

router = APIRouter(tags=["experiments"])
log = get_logger("atlas.api.experiments")
ProvidersDep = Annotated[Providers, Depends(get_providers)]

ExperimentState = Literal["running", "closed"]
SERIES_KEY = r"^(check_in\.)?[a-z0-9][a-z0-9_]{0,59}$"


def refused(error: ExperimentError) -> ApiError:
    return ApiError(error.status, error.code, error.message)


class ExperimentOut(BaseModel):
    id: uuid.UUID
    title: str
    question: str
    # The atlas items it concerns that are in the atlas now.
    linked: list[NodeSummary]
    # What is watched: a series key, or a check-in measure written `check_in.mood`.
    series_key: str | None
    starts_on: datetime.date
    ends_on: datetime.date
    state: ExperimentState
    # Its last day has passed and the owner has not yet closed it.
    ended: bool
    # The note in which the owner said how it went.
    outcome_source_id: uuid.UUID | None
    closed_at: datetime.datetime | None


class Watchable(BaseModel):
    key: str
    name: str
    unit: str


class ExperimentList(BaseModel):
    # The running ones first, then the newest.
    experiments: list[ExperimentOut]
    # What an experiment can watch.
    watchable: list[Watchable]


class ExperimentCreate(BaseModel):
    title: str = Field(max_length=library.MAX_TITLE_CHARS)
    question: str = Field(default="", max_length=library.MAX_QUESTION_CHARS)
    linked_node_ids: list[uuid.UUID] = Field(default=[], max_length=library.MAX_LINKED)
    series_key: str | None = Field(default=None, pattern=SERIES_KEY)
    starts_on: datetime.date
    ends_on: datetime.date


class ExperimentEdit(BaseModel):
    title: str | None = Field(default=None, max_length=library.MAX_TITLE_CHARS)
    question: str | None = Field(default=None, max_length=library.MAX_QUESTION_CHARS)
    linked_node_ids: list[uuid.UUID] | None = Field(default=None, max_length=library.MAX_LINKED)
    series_key: str | None = Field(default=None, pattern=SERIES_KEY)
    starts_on: datetime.date | None = None
    ends_on: datetime.date | None = None
    # Close it. An experiment is not opened again.
    state: Literal["closed"] | None = None
    # How it went, in the owner's words. It becomes a note and goes through the
    # pipeline. Sent with `state: closed`, or later for one closed without it.
    outcome: str | None = Field(default=None, max_length=library.MAX_NOTE_CHARS)

    @model_validator(mode="after")
    def something(self) -> "ExperimentEdit":
        if not self.model_fields_set:
            raise ValueError("give something to change")
        return self


class WatchedValue(BaseModel):
    at: datetime.datetime
    value: float


class WatchedOut(BaseModel):
    """The watched signal over the experiment's days, as entered or read from the
    owner's files. Nothing is worked out from the values."""

    key: str
    name: str
    unit: str
    # False when the series is no longer there.
    found: bool
    since: datetime.datetime
    until: datetime.datetime
    values: list[WatchedValue]


def today(db: Session) -> datetime.date:
    return library.now(db).astimezone(datetime.UTC).date()


def _out(row: Experiment, graph: GraphStore, day: datetime.date) -> ExperimentOut:
    # Read through the graph store, so a deleted item is not named again.
    nodes = [graph.node(node_id) for node_id in library.linked_ids(row)]
    return ExperimentOut(
        id=row.id,
        title=row.title,
        question=row.question,
        linked=[summary_of(node) for node in nodes if node is not None],
        series_key=row.series_key,
        starts_on=row.starts_on,
        ends_on=row.ends_on,
        state=row.state,
        ended=row.state == library.RUNNING and row.ends_on < day,
        outcome_source_id=row.outcome_source_id,
        closed_at=row.closed_at,
    )


@router.get("/experiments")
def list_experiments(db: DbDep) -> ExperimentList:
    graph, day = load_graph(db), today(db)
    return ExperimentList(
        experiments=[_out(row, graph, day) for row in library.listing(db)],
        watchable=[
            Watchable(key=key, name=name, unit=unit) for key, name, unit in library.choices(db)
        ],
    )


@router.post("/experiments", status_code=201)
def create_experiment(body: ExperimentCreate, auth: AuthDep, db: DbDep) -> ExperimentOut:
    graph = load_graph(db)
    try:
        row = library.create(
            db,
            auth.user_id,
            graph,
            title=body.title,
            question=body.question,
            linked_node_ids=body.linked_node_ids,
            series_key=body.series_key,
            starts_on=body.starts_on,
            ends_on=body.ends_on,
        )
    except ExperimentError as error:
        raise refused(error) from error
    log.info("experiments.created", experiment_id=str(row.id))
    return _out(row, graph, today(db))


@router.get("/experiments/{experiment_id}")
def get_experiment(experiment_id: uuid.UUID, db: DbDep) -> ExperimentOut:
    try:
        row = library.get(db, experiment_id)
    except ExperimentError as error:
        raise refused(error) from error
    return _out(row, load_graph(db), today(db))


@router.patch("/experiments/{experiment_id}")
def edit_experiment(
    experiment_id: uuid.UUID, body: ExperimentEdit, db: DbDep, providers: ProvidersDep
) -> ExperimentOut:
    sent: dict[str, Any] = {
        name: getattr(body, name)
        for name in body.model_fields_set
        if name not in ("state", "outcome")
    }
    graph = load_graph(db)
    try:
        row = library.get(db, experiment_id)
        before = row.state
        if sent:
            library.edit(db, row, graph, sent)
        if body.state is not None or (body.outcome or "").strip():
            if body.state is None and row.state != library.CLOSED:
                raise ExperimentError("not_closed", "Say how it went when you close it.", 409)
            library.close(db, row, providers.blobs, body.outcome)
    except ExperimentError as error:
        raise refused(error) from error
    if row.state != before:
        log.info("experiments.closed", experiment_id=str(row.id))
    return _out(row, graph, today(db))


@router.delete("/experiments/{experiment_id}", status_code=204)
def delete_experiment(experiment_id: uuid.UUID, db: DbDep) -> None:
    try:
        library.remove(db, library.get(db, experiment_id))
    except ExperimentError as error:
        raise refused(error) from error
    log.info("experiments.removed", experiment_id=str(experiment_id))


@router.get("/experiments/{experiment_id}/watched")
def get_watched(experiment_id: uuid.UUID, db: DbDep) -> WatchedOut | None:
    """The watched signal over the experiment's days, for its chart. Null when the
    experiment watches nothing."""
    try:
        row = library.get(db, experiment_id)
    except ExperimentError as error:
        raise refused(error) from error
    found = library.watched(db, row)
    if found is None:
        return None
    since, until = library.period(row)
    return WatchedOut(
        key=found.key,
        name=found.name,
        unit=found.unit,
        found=found.found,
        since=since,
        until=until,
        values=[WatchedValue(at=at, value=value) for at, value in found.values],
    )
