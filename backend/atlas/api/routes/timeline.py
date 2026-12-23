"""The timeline (plan v2 section 9.11): sources, atlas events, therapy appointments
regimen changes and the owner's own calendar over a period, read from where each lives."""

import datetime
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import AwareDatetime, BaseModel

from atlas.api.deps import DbDep
from atlas.api.errors import ApiError
from atlas.graph.store import load_graph
from atlas.timeline import entries

router = APIRouter(tags=["timeline"])

Kind = Literal[
    "source",
    "event",
    "appointment",
    "regimen_started",
    "regimen_changed",
    "regimen_ended",
    "calendar",
    "practice_session",
    "journey",
    "experiment",
]
# Asked for with nothing else given: three months back, and three ahead for what is planned.
DEFAULT_BACK = datetime.timedelta(days=90)
DEFAULT_AHEAD = datetime.timedelta(days=90)


class TimelineEntry(BaseModel):
    kind: Kind
    # For an entry known only by its date, noon UTC of that date; see `date_only`.
    at: datetime.datetime
    date_only: bool
    ends_at: datetime.datetime | None
    title: str
    detail: str
    # The source, atlas event, appointment or regimen the entry stands for.
    ref_id: uuid.UUID | None
    # A source's kind, or how precisely an event's date is known.
    sub_kind: str | None
    planned: bool
    # An atlas event that is still a hypothesis is shown as one.
    is_hypothesis: bool


class TimelineOut(BaseModel):
    since: datetime.datetime
    until: datetime.datetime
    # Oldest first.
    entries: list[TimelineEntry]


@router.get("/timeline")
def get_timeline(
    db: DbDep,
    since: AwareDatetime | None = None,
    until: AwareDatetime | None = None,
    kinds: Annotated[list[Kind] | None, Query()] = None,
) -> TimelineOut:
    now = datetime.datetime.now(datetime.UTC)
    start = since or (until or now) - DEFAULT_BACK
    end = until or (since + DEFAULT_BACK + DEFAULT_AHEAD if since else now + DEFAULT_AHEAD)
    if end <= start:
        raise ApiError(422, "period_empty", "The period ends before it starts.")
    if end - start > entries.MAX_SPAN:
        raise ApiError(422, "period_too_long", "Ask for five years or less.")
    wanted = frozenset(kinds) if kinds else None
    # The atlas is read only when events are asked for.
    graph = load_graph(db) if wanted is None or entries.EVENT in wanted else None
    found = entries.gather(db, graph, start, end, wanted)
    return TimelineOut(
        since=start,
        until=end,
        entries=[
            TimelineEntry(
                kind=entry.kind,
                at=entry.at,
                date_only=entry.date_only,
                ends_at=entry.ends_at,
                title=entry.title,
                detail=entry.detail,
                ref_id=entry.ref_id,
                sub_kind=entry.sub_kind,
                planned=entry.planned,
                is_hypothesis=entry.is_hypothesis,
            )
            for entry in found
        ],
    )
