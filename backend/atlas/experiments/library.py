"""Experiments (plan v2 section 9.9): "I'm trying X for four weeks."

An experiment is the owner's own: a title, the question it tests, the atlas items it
concerns, a signal to watch, and dates. Nothing here asks a model anything, and
nothing here says whether it worked: at the end the owner says how it went, and the
values of the signal over the period are shown as they are.

What is watched is read, never written: a series of the owner's, or one measure of
their check-ins (rule 15).
"""

import datetime
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import CheckIn, Experiment, SignalPoint, SignalSeries
from atlas.domain.generated.vocabulary import SourceKind
from atlas.experiments.errors import ExperimentError
from atlas.graph.store import GraphStore
from atlas.pipeline import sources
from atlas.providers.base import BlobStore
from atlas.signals import series as signals

RUNNING, CLOSED = "running", "closed"
STATES = (RUNNING, CLOSED)

MAX_TITLE_CHARS = 120
MAX_QUESTION_CHARS = 600
MAX_NOTE_CHARS = 20_000
MAX_LINKED = 12
MAX_DAYS = 366
MAX_VALUES = 5000
NOTE_TITLE = "Experiment note"

# The check-in's own measures, written with a dot so none can be taken for a series
# key (a key holds no dot). Name and unit as shown beside the chart.
CHECK_IN = "check_in."
CHECK_IN_MEASURES: dict[str, tuple[str, str]] = {
    "check_in.mood": ("Mood", "1 to 5"),
    "check_in.energy": ("Energy", "1 to 5"),
    "check_in.sleep_hours": ("Sleep, from check-ins", "hours"),
    "check_in.sleep_quality": ("Sleep quality", "1 to 5"),
}
# What the owner may change while it runs. Once closed only the title changes.
EDITABLE: dict[str, frozenset[str]] = {
    RUNNING: frozenset({
        "title", "question", "linked_node_ids", "series_key", "starts_on", "ends_on",
    }),
    CLOSED: frozenset({"title"}),
}  # fmt: skip


def now(session: Session) -> datetime.datetime:
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return now


def _title(value: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ExperimentError("title_empty", "Give it a name.")
    if len(cleaned) > MAX_TITLE_CHARS:
        raise ExperimentError("title_too_long", "That is too long.")
    return cleaned


def _question(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) > MAX_QUESTION_CHARS:
        raise ExperimentError("question_too_long", "That is too long.")
    return cleaned


def _dates(starts_on: datetime.date, ends_on: datetime.date) -> None:
    if ends_on < starts_on:
        raise ExperimentError("dates_backwards", "It ends before it starts.")
    if (ends_on - starts_on).days >= MAX_DAYS:
        raise ExperimentError("too_long", "An experiment runs for a year at most.")


def _series(session: Session, key: str | None) -> str | None:
    """A series of the owner's, or a check-in measure. Nothing else can be watched."""
    if key is None or not key.strip():
        return None
    key = key.strip()
    if key in CHECK_IN_MEASURES:
        return key
    if key.startswith(CHECK_IN) or signals.find(session, key) is None:
        raise ExperimentError("series_not_found", "No such series.")
    return key


def _linked(graph: GraphStore, ids: list[uuid.UUID]) -> list[str]:
    """Items that are in the atlas now. A deleted item, or one a job derived, is not
    one of them."""
    kept: list[str] = []
    for node_id in ids:
        if graph.node(node_id) is None:
            raise ExperimentError("item_not_found", "That is not an item in your atlas.")
        if str(node_id) not in kept:
            kept.append(str(node_id))
    if len(kept) > MAX_LINKED:
        raise ExperimentError("too_many_items", "That is too many items for one experiment.")
    return kept


def linked_ids(row: Experiment) -> list[uuid.UUID]:
    found: list[uuid.UUID] = []
    for value in row.linked_node_ids or []:
        try:
            found.append(uuid.UUID(str(value)))
        except ValueError:
            continue
    return found


def get(session: Session, experiment_id: uuid.UUID) -> Experiment:
    row = session.get(Experiment, experiment_id)
    if row is None:
        raise ExperimentError("experiment_not_found", "No such experiment.", status=404)
    return row


def listing(session: Session) -> list[Experiment]:
    """Every experiment: the running ones first, then the newest."""
    return list(
        session.scalars(
            select(Experiment).order_by(
                Experiment.state.desc(), Experiment.starts_on.desc(), Experiment.id.desc()
            )
        )
    )


def create(
    session: Session,
    user_id: uuid.UUID,
    graph: GraphStore,
    *,
    title: str,
    question: str,
    linked_node_ids: list[uuid.UUID],
    series_key: str | None,
    starts_on: datetime.date,
    ends_on: datetime.date,
) -> Experiment:
    _dates(starts_on, ends_on)
    row = Experiment(
        user_id=user_id,
        title=_title(title),
        question=_question(question),
        linked_node_ids=_linked(graph, linked_node_ids),
        series_key=_series(session, series_key),
        starts_on=starts_on,
        ends_on=ends_on,
        state=RUNNING,
    )
    session.add(row)
    session.flush()
    return row


def edit(session: Session, row: Experiment, graph: GraphStore, fields: dict[str, Any]) -> None:
    """Change what the owner wrote. `fields` holds only what was sent."""
    if set(fields) - EDITABLE[row.state]:
        raise ExperimentError("closed_fixed", "A closed experiment is kept as it was.", 409)
    if "title" in fields:
        row.title = _title(fields["title"] or "")
    if "question" in fields:
        row.question = _question(fields["question"] or "")
    if "linked_node_ids" in fields:
        row.linked_node_ids = _linked(graph, fields["linked_node_ids"] or [])
    if "series_key" in fields:
        row.series_key = _series(session, fields["series_key"])
    if fields.get("starts_on") is not None:
        row.starts_on = fields["starts_on"]
    if fields.get("ends_on") is not None:
        row.ends_on = fields["ends_on"]
    _dates(row.starts_on, row.ends_on)
    row.updated_at = func.now()
    session.flush()


def close(session: Session, row: Experiment, blobs: BlobStore, note: str | None) -> None:
    """Close an experiment, with how the owner said it went. The answer becomes a
    source of kind `note` and goes through the pipeline. An experiment has one such
    note; one closed without it can be given it later."""
    text = (note or "").strip()
    if len(text) > MAX_NOTE_CHARS:
        raise ExperimentError("note_too_long", "That note is too long.")
    if text and row.outcome_source_id is not None:
        raise ExperimentError("note_exists", "This experiment already has its note.", 409)
    at = now(session)
    if text:
        source = sources.create_text_source(
            session,
            row.user_id,
            blobs,
            kind=SourceKind.NOTE,
            title=NOTE_TITLE,
            occurred_at=at,
            text=text,
            # Two experiments may end with the same few words.
            unique=False,
        )
        row.outcome_source_id = source.id
    if row.state != CLOSED:
        row.state = CLOSED
        row.closed_at = at
    row.updated_at = func.now()
    session.flush()


def remove(session: Session, row: Experiment) -> None:
    """Remove an experiment. Its note, a source of its own, stays."""
    session.delete(row)
    session.flush()


# --- What was watched --------------------------------------------------------------


@dataclass(frozen=True)
class Watched:
    """The signal of an experiment over its days. `found` is false when the series is
    no longer there."""

    key: str
    name: str
    unit: str
    found: bool
    values: list[tuple[datetime.datetime, float]]


def period(row: Experiment) -> tuple[datetime.datetime, datetime.datetime]:
    """From the start of the first day to the end of the last, in UTC."""
    start = datetime.datetime.combine(row.starts_on, datetime.time(), datetime.UTC)
    end = datetime.datetime.combine(
        row.ends_on + datetime.timedelta(days=1), datetime.time(), datetime.UTC
    )
    return start, end


def watched(session: Session, row: Experiment) -> Watched | None:
    """The values of the watched signal over the experiment's days, oldest first, as
    they were entered or read from the owner's files. Nothing is worked out from them."""
    key = row.series_key
    if key is None:
        return None
    since, until = period(row)
    if key in CHECK_IN_MEASURES:
        name, unit = CHECK_IN_MEASURES[key]
        column = getattr(CheckIn, key.removeprefix(CHECK_IN))
        found = session.execute(
            select(CheckIn.at, column)
            .where(CheckIn.at >= since, CheckIn.at < until, column.is_not(None))
            .order_by(CheckIn.at, CheckIn.id)
            .limit(MAX_VALUES)
        ).all()
        return Watched(key, name, unit, True, [(at, float(value)) for at, value in found])
    series = signals.find(session, key)
    if series is None:
        return Watched(key, key, "", False, [])
    points = session.execute(
        select(SignalPoint.at, SignalPoint.value)
        .where(SignalPoint.series_id == series.id, SignalPoint.at >= since, SignalPoint.at < until)
        .order_by(SignalPoint.at, SignalPoint.id)
        .limit(MAX_VALUES)
    ).all()
    return Watched(key, series.name, series.unit, True, [(at, value) for at, value in points])


def choices(session: Session) -> list[tuple[str, str, str]]:
    """What can be watched: the check-in's measures, then every series of the owner's.
    (key, name, unit)."""
    found = [(key, name, unit) for key, (name, unit) in CHECK_IN_MEASURES.items()]
    for row in session.scalars(select(SignalSeries).order_by(SignalSeries.name, SignalSeries.id)):
        found.append((row.key, row.name, row.unit))
    return found
