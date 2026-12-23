"""Signal series and their points (plan v2 sections 6B and 9.6).

A series is one measure the owner keeps: steps, hours of sleep, weight, or one of
their own. Its points come from the owner's own entry or from an importer reading
the owner's own file. Nothing here is inferred, and no model writes a point
(rule 15). A series holds one value for one moment, which is what lets a file be
imported twice without a duplicate: the second time finds every moment taken.

The data is shown as it is. Nothing here reads a value for meaning, and no series is
charted until the owner switches it on.
"""

import datetime
import math
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from atlas.db.ids import new_id
from atlas.db.models import SignalPoint, SignalSeries
from atlas.signals.errors import SignalError

MANUAL, IMPORT = "manual", "import"
MAX_NAME_CHARS = 80
MAX_UNIT_CHARS = 24
MAX_POINTS_READ = 20_000
BATCH = 1000
KEY_PATTERN = r"^[a-z0-9][a-z0-9_]{0,59}$"
_KEY = re.compile(KEY_PATTERN)


def own_key() -> str:
    """A key for a series the owner names themselves. It says nothing of the name: a
    key travels in addresses, which a server's log prints, and a name is the owner's
    own words (rule 9). Only the fixed keys of known measures are words."""
    return f"custom_{new_id().hex[-10:]}"


def clean_key(key: str) -> str:
    if not _KEY.match(key):
        raise SignalError("key_invalid", "No such series.", status=404)
    return key


def _name(name: str) -> str:
    cleaned = " ".join(name.split())
    if not cleaned:
        raise SignalError("name_missing", "Give the series a name.")
    if len(cleaned) > MAX_NAME_CHARS:
        raise SignalError("name_too_long", f"Keep the name under {MAX_NAME_CHARS} characters.")
    return cleaned


def _unit(unit: str) -> str:
    cleaned = unit.strip()
    if len(cleaned) > MAX_UNIT_CHARS:
        raise SignalError("unit_too_long", f"Keep the unit under {MAX_UNIT_CHARS} characters.")
    return cleaned


def _now(session: Session) -> datetime.datetime:
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return now


def find(session: Session, key: str) -> SignalSeries | None:
    return session.scalars(select(SignalSeries).where(SignalSeries.key == key)).first()


def get(session: Session, key: str) -> SignalSeries:
    row = find(session, clean_key(key))
    if row is None:
        raise SignalError("series_not_found", "No such series.", status=404)
    return row


def by_name(session: Session, name: str) -> SignalSeries | None:
    return session.scalars(
        select(SignalSeries).where(func.lower(SignalSeries.name) == " ".join(name.split()).lower())
    ).first()


def fit_name(name: str) -> str:
    """A name as a file gives it, cut to the length a series name may have: a file is
    not refused for a long name the owner never typed here."""
    return " ".join(name.split())[:MAX_NAME_CHARS].rstrip()


def _taken(session: Session, name: str, but: uuid.UUID | None = None) -> bool:
    """Whether a series other than `but` already has the name."""
    found = select(SignalSeries.id).where(func.lower(SignalSeries.name) == name.lower())
    if but is not None:
        found = found.where(SignalSeries.id != but)
    return session.scalars(found.limit(1)).first() is not None


def create(session: Session, user_id: uuid.UUID, *, name: str, unit: str = "") -> SignalSeries:
    """A series the owner makes by hand. It is theirs on purpose, so it starts on."""
    cleaned = _name(name)
    if _taken(session, cleaned):
        raise SignalError("series_exists", "There is already a series by that name.", status=409)
    row = SignalSeries(
        user_id=user_id, key=own_key(), name=cleaned, unit=_unit(unit), origin=MANUAL, visible=True
    )
    session.add(row)
    session.flush()
    return row


def ensure(
    session: Session, user_id: uuid.UUID, *, key: str, name: str, unit: str, importer: str
) -> SignalSeries:
    """The series an importer writes to, made if it is not there. A series first made
    by an import starts switched off: the owner chooses what is charted."""
    row = find(session, key)
    if row is None:
        row = SignalSeries(
            user_id=user_id,
            key=key,
            name=_name(fit_name(name)),
            unit=unit.strip()[:MAX_UNIT_CHARS],
            origin=IMPORT,
            importer=importer,
            visible=False,
        )
        session.add(row)
        session.flush()
    return row


def change(
    session: Session,
    row: SignalSeries,
    *,
    name: str | None = None,
    unit: str | None = None,
    visible: bool | None = None,
) -> SignalSeries:
    if name is not None:
        cleaned = _name(name)
        # An import finds its series by name, so two series must not share one.
        if _taken(session, cleaned, but=row.id):
            raise SignalError(
                "series_exists", "There is already a series by that name.", status=409
            )
        row.name = cleaned
    if unit is not None:
        row.unit = _unit(unit)
    if visible is not None:
        row.visible = visible
    row.updated_at = _now(session)
    session.flush()
    return row


def remove(session: Session, row: SignalSeries) -> None:
    """Remove a series and every point of it."""
    session.delete(row)
    session.flush()


@dataclass(frozen=True)
class Listed:
    series: SignalSeries
    points: int
    first_at: datetime.datetime | None
    last_at: datetime.datetime | None


def listing(session: Session) -> list[Listed]:
    """Every series by name, with how many points it holds and over what time."""
    counts = (
        select(
            SignalPoint.series_id.label("series_id"),
            func.count().label("points"),
            func.min(SignalPoint.at).label("first_at"),
            func.max(SignalPoint.at).label("last_at"),
        )
        .group_by(SignalPoint.series_id)
        .subquery()
    )
    rows = session.execute(
        select(SignalSeries, counts.c.points, counts.c.first_at, counts.c.last_at)
        .outerjoin(counts, counts.c.series_id == SignalSeries.id)
        .order_by(func.lower(SignalSeries.name), SignalSeries.id)
    )
    return [Listed(series, points or 0, first, last) for series, points, first, last in rows]


def clean_value(value: float) -> float:
    if not math.isfinite(value):
        raise SignalError("value_invalid", "Give a number.")
    return float(value)


def add_point(
    session: Session, row: SignalSeries, *, at: datetime.datetime, value: float
) -> SignalPoint:
    """A value entered by hand. Entering one for a moment that has one changes it."""
    if at.tzinfo is None:
        raise SignalError("time_needs_zone", "Give the time with its time zone.")
    number = clean_value(value)
    point = session.scalars(
        select(SignalPoint).where(SignalPoint.series_id == row.id, SignalPoint.at == at)
    ).first()
    if point is None:
        point = SignalPoint(user_id=row.user_id, series_id=row.id, at=at, value=number)
        session.add(point)
    else:
        point.value, point.import_id = number, None
    session.flush()
    return point


def remove_point(session: Session, row: SignalSeries, point_id: uuid.UUID) -> None:
    point = session.get(SignalPoint, point_id)
    if point is None or point.series_id != row.id:
        raise SignalError("point_not_found", "No such value.", status=404)
    session.delete(point)
    session.flush()


def points(
    session: Session,
    row: SignalSeries,
    *,
    since: datetime.datetime | None = None,
    until: datetime.datetime | None = None,
    limit: int = MAX_POINTS_READ,
) -> list[SignalPoint]:
    """The points of a series, oldest first; the latest ones when there are more than
    the limit."""
    query = (
        select(SignalPoint)
        .where(SignalPoint.series_id == row.id)
        .order_by(SignalPoint.at.desc(), SignalPoint.id.desc())
        .limit(max(1, min(limit, MAX_POINTS_READ)))
    )
    if since is not None:
        query = query.where(SignalPoint.at >= since)
    if until is not None:
        query = query.where(SignalPoint.at < until)
    return list(reversed(list(session.scalars(query))))


def write_imported(
    session: Session,
    row: SignalSeries,
    readings: Iterable[tuple[datetime.datetime, float]],
    import_id: uuid.UUID | None,
) -> int:
    """Write what an importer read for one series. A moment that already has a value
    keeps its row: the value is brought up to date when the file says otherwise, and no
    second row is made. Returns how many new points were added."""
    added = 0
    batch: list[dict[str, object]] = []

    def flush() -> int:
        if not batch:
            return 0
        # The same moment twice in one statement cannot be written; the last one read wins.
        unique = {entry["at"]: entry for entry in batch}
        before = session.scalar(
            select(func.count()).select_from(SignalPoint).where(SignalPoint.series_id == row.id)
        )
        statement = insert(SignalPoint).values(list(unique.values()))
        session.execute(
            statement.on_conflict_do_update(
                constraint="uq_signal_points_at",
                set_={"value": statement.excluded.value},
                where=SignalPoint.value != statement.excluded.value,
            )
        )
        after = session.scalar(
            select(func.count()).select_from(SignalPoint).where(SignalPoint.series_id == row.id)
        )
        batch.clear()
        return (after or 0) - (before or 0)

    for at, value in readings:
        batch.append(
            {
                "id": new_id(),
                "user_id": row.user_id,
                "series_id": row.id,
                "at": at,
                "value": clean_value(value),
                "import_id": import_id,
            }
        )
        if len(batch) >= BATCH:
            added += flush()
    added += flush()
    session.execute(
        update(SignalSeries).where(SignalSeries.id == row.id).values(updated_at=func.now())
    )
    return added
