"""What the timeline shows, gathered from where each thing lives (M23-T1).

Nothing is copied or stored: every entry is read from its own table at the time of
asking. Atlas events come through the graph store, so a soft-deleted event, or one
from a source still under review, is not there. No model is involved and nothing
here is given to one.
"""

import datetime
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.calendar import feeds
from atlas.db.models import (
    Experiment,
    Journey,
    Practice,
    PracticeSession,
    Regimen,
    Source,
    Substance,
    TherapyAppointment,
)
from atlas.domain.generated.vocabulary import NodeType, SourceKind, Status
from atlas.graph.store import GraphStore

SOURCE = "source"
EVENT = "event"
APPOINTMENT = "appointment"
REGIMEN_STARTED = "regimen_started"
REGIMEN_CHANGED = "regimen_changed"
REGIMEN_ENDED = "regimen_ended"
CALENDAR = "calendar"
PRACTICE_SESSION = "practice_session"
JOURNEY = "journey"
EXPERIMENT = "experiment"
REGIMEN_KINDS = frozenset({REGIMEN_STARTED, REGIMEN_CHANGED, REGIMEN_ENDED})
KINDS = (
    SOURCE,
    EVENT,
    APPOINTMENT,
    REGIMEN_STARTED,
    REGIMEN_CHANGED,
    REGIMEN_ENDED,
    CALENDAR,
    PRACTICE_SESSION,
    JOURNEY,
    EXPERIMENT,
)
MAX_ENTRIES = 2000
MAX_SPAN = datetime.timedelta(days=366 * 5)
# An event the atlas can place: `when` known to the day, the month or the year.
_PLACED = frozenset({"day", "month", "year", "approximate"})


@dataclass(frozen=True)
class Entry:
    kind: str
    # For something known only by its date: noon UTC of that date, with `date_only`.
    at: datetime.datetime
    date_only: bool
    # Content: the owner's own words. Never logged.
    title: str
    detail: str = ""
    # What the entry opens: a source, an atlas event, an appointment, a regimen.
    ref_id: uuid.UUID | None = None
    # A source's kind, or how precisely an event's date is known.
    sub_kind: str | None = None
    planned: bool = False
    # True for an atlas event no one has confirmed (rule 11).
    is_hypothesis: bool = False
    ends_at: datetime.datetime | None = None


def noon(day: datetime.date) -> datetime.datetime:
    return datetime.datetime.combine(day, datetime.time(12), datetime.UTC)


def _within(at: datetime.datetime, since: datetime.datetime, until: datetime.datetime) -> bool:
    return since <= at < until


def sources(session: Session, since: datetime.datetime, until: datetime.datetime) -> list[Entry]:
    """Everything the owner brought in or wrote. A check-in's note is left out: the
    check-in itself is on the mood line."""
    rows = session.scalars(
        select(Source).where(
            Source.occurred_at >= since,
            Source.occurred_at < until,
            Source.kind != SourceKind.CHECK_IN.value,
        )
    )
    return [
        Entry(SOURCE, row.occurred_at, False, row.title, ref_id=row.id, sub_kind=row.kind)
        for row in rows
    ]


def _event_day(value: object) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def events(graph: GraphStore, since: datetime.datetime, until: datetime.datetime) -> list[Entry]:
    """Dated occasions from the atlas, past and planned. One with no date the atlas
    can place is not on the line."""
    found = []
    for node in graph.nodes():
        if node.type != NodeType.EVENT.value:
            continue
        precision = str(node.attributes.get("precision") or "day")
        day = _event_day(node.attributes.get("when"))
        if day is None or precision not in _PLACED:
            continue
        at = noon(day)
        if not _within(at, since, until):
            continue
        found.append(
            Entry(
                EVENT,
                at,
                True,
                node.name,
                ref_id=node.id,
                sub_kind=precision,
                planned=node.attributes.get("occurrence") == "planned",
                is_hypothesis=node.status == Status.HYPOTHESIS.value,
            )
        )
    return found


def appointments(
    session: Session, since: datetime.datetime, until: datetime.datetime
) -> list[Entry]:
    rows = session.scalars(
        select(TherapyAppointment).where(
            TherapyAppointment.at >= since, TherapyAppointment.at < until
        )
    )
    return [Entry(APPOINTMENT, row.at, False, "Therapy appointment", ref_id=row.id) for row in rows]


def regimen_changes(
    session: Session, since: datetime.datetime, until: datetime.datetime
) -> list[Entry]:
    """Each start, change of dose and end of something the owner takes. A regimen that
    begins the day after another of the same substance ended is a change, and that
    ending is not listed on its own. The dose is the owner's text, as typed."""
    rows = session.execute(
        select(Regimen, Substance.name)
        .join(Substance, Substance.id == Regimen.substance_id)
        .order_by(Regimen.started_on, Regimen.id)
    ).all()
    one_day = datetime.timedelta(days=1)
    ended: dict[tuple[uuid.UUID, datetime.date], Regimen] = {
        (row.substance_id, row.ended_on): row for row, _ in rows if row.ended_on is not None
    }
    started = {(row.substance_id, row.started_on) for row, _ in rows}
    found = []
    for row, name in rows:
        before = ended.get((row.substance_id, row.started_on - one_day))
        if before is not None and before.id != row.id:
            entry = Entry(
                REGIMEN_CHANGED,
                noon(row.started_on),
                True,
                name,
                detail=f"{before.dose_text.strip()} → {row.dose_text.strip()}",
                ref_id=row.id,
            )
        else:
            entry = Entry(
                REGIMEN_STARTED,
                noon(row.started_on),
                True,
                name,
                detail=row.dose_text.strip(),
                ref_id=row.id,
            )
        found.append(entry)
        if row.ended_on is not None and (row.substance_id, row.ended_on + one_day) not in started:
            found.append(
                Entry(
                    REGIMEN_ENDED,
                    noon(row.ended_on),
                    True,
                    name,
                    detail=row.dose_text.strip(),
                    ref_id=row.id,
                )
            )
    return [entry for entry in found if _within(entry.at, since, until)]


def calendar_items(
    session: Session, since: datetime.datetime, until: datetime.datetime
) -> list[Entry]:
    """What was last read from the owner's own calendar. An all-day occasion is placed
    at noon of its date."""
    return [
        Entry(
            CALENDAR,
            noon(row.starts_at.date()) if row.all_day else row.starts_at,
            row.all_day,
            row.title,
            ref_id=row.id,
            ends_at=None if row.all_day else row.ends_at,
        )
        for row in feeds.items(session, since, until)
    ]


def practice_sessions(
    session: Session, since: datetime.datetime, until: datetime.datetime
) -> list[Entry]:
    """Each time the owner did a practice, by the practice's name."""
    rows = session.execute(
        select(PracticeSession, Practice.title)
        .join(Practice, Practice.id == PracticeSession.practice_id)
        .where(PracticeSession.started_at >= since, PracticeSession.started_at < until)
    ).all()
    return [
        Entry(
            PRACTICE_SESSION,
            row.started_at,
            False,
            title,
            ref_id=row.id,
            ends_at=row.ended_at,
        )
        for row, title in rows
    ]


def journeys(session: Session, since: datetime.datetime, until: datetime.datetime) -> list[Entry]:
    """Each journey, by the name the owner gave it: when it was held, or while it is
    still ahead, when it is planned for."""
    found = []
    for row in session.scalars(select(Journey)):
        at = row.started_at or row.planned_for
        if at is None or not since <= at < until:
            continue
        found.append(
            Entry(
                JOURNEY,
                at,
                False,
                row.title,
                ref_id=row.id,
                ends_at=row.ended_at,
                planned=row.started_at is None,
            )
        )
    return found


def experiments(
    session: Session, since: datetime.datetime, until: datetime.datetime
) -> list[Entry]:
    """Each experiment, by the name the owner gave it, from its first day to its last."""
    found = []
    for row in session.scalars(select(Experiment)):
        at = noon(row.starts_on)
        if not since <= at < until:
            continue
        found.append(
            Entry(
                EXPERIMENT,
                at,
                True,
                row.title,
                ref_id=row.id,
                ends_at=noon(row.ends_on),
                planned=at > datetime.datetime.now(datetime.UTC),
            )
        )
    return found


def gather(
    session: Session,
    graph: GraphStore | None,
    since: datetime.datetime,
    until: datetime.datetime,
    kinds: frozenset[str] | None = None,
) -> list[Entry]:
    """Every entry of the period, oldest first. `graph` is asked for only when
    events are wanted."""
    wanted = frozenset(KINDS) if kinds is None else kinds
    found: list[Entry] = []
    if SOURCE in wanted:
        found += sources(session, since, until)
    if EVENT in wanted and graph is not None:
        found += events(graph, since, until)
    if APPOINTMENT in wanted:
        found += appointments(session, since, until)
    if wanted & REGIMEN_KINDS:
        found += [e for e in regimen_changes(session, since, until) if e.kind in wanted]
    if PRACTICE_SESSION in wanted:
        found += practice_sessions(session, since, until)
    if JOURNEY in wanted:
        found += journeys(session, since, until)
    if EXPERIMENT in wanted:
        found += experiments(session, since, until)
    if CALENDAR in wanted:
        found += calendar_items(session, since, until)
    found.sort(key=lambda entry: (entry.at, entry.kind, str(entry.ref_id)))
    return found[-MAX_ENTRIES:]
