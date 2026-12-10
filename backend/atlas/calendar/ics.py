"""Reading a calendar file (RFC 5545), as far as the timeline needs it.

Taken from each occasion: when it starts and ends, its title, and its repetition.
Everything else in the file (places, descriptions, guests, alarms) is passed over and
never stored. A repeating occasion is laid out over a window around now.
"""

import datetime
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dateutil.rrule import rrulestr

UTC = datetime.UTC
MAX_ITEMS = 5000
MAX_TITLE_CHARS = 200
# A repeating occasion gives at most this many of its dates.
MAX_REPEATS = 800


class NotACalendar(Exception):
    """The file is not a calendar this app can read."""


@dataclass(frozen=True)
class Occasion:
    uid: str
    starts_at: datetime.datetime
    ends_at: datetime.datetime | None
    all_day: bool
    # Content: the owner's own calendar. Never logged.
    title: str


@dataclass
class _Event:
    uid: str = ""
    title: str = ""
    start: datetime.datetime | None = None
    end: datetime.datetime | None = None
    duration: datetime.timedelta | None = None
    all_day: bool = False
    rules: list[str] = field(default_factory=list)
    excluded: set[datetime.datetime] = field(default_factory=set)
    # For one changed date of a repeating occasion: the date it stands in for.
    stands_for: datetime.datetime | None = None
    cancelled: bool = False


def _lines(text: str) -> Iterator[tuple[str, dict[str, str], str]]:
    """Each content line as its name, its parameters and its value, unfolded."""
    unfolded = re.sub(r"\r?\n[ \t]", "", text)
    for line in unfolded.splitlines():
        head, colon, value = line.partition(":")
        if not colon:
            continue
        # A quoted parameter may hold a colon of its own.
        while head.count('"') % 2 == 1 and ":" in value:
            more, _, value = value.partition(":")
            head = f"{head}:{more}"
        name, *raw = head.split(";")
        params = {}
        for one in raw:
            key, _, param = one.partition("=")
            params[key.upper()] = param.strip('"')
        yield name.upper(), params, value


def _text(value: str) -> str:
    out = re.sub(r"\\([nN,;\\])", lambda m: " " if m.group(1) in "nN" else m.group(1), value)
    return " ".join(out.split())[:MAX_TITLE_CHARS]


def _zone(name: str | None) -> datetime.tzinfo:
    if not name:
        return UTC  # A time with no zone is read as UTC.
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return UTC


def _moment(value: str, params: dict[str, str]) -> tuple[datetime.datetime, bool] | None:
    """A date or a date and time, in UTC, and whether it was a plain date."""
    value = value.strip()
    try:
        if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", value):
            day = datetime.datetime.strptime(value[:8], "%Y%m%d").replace(tzinfo=UTC)
            return day, True
        zone = UTC if value.endswith("Z") else _zone(params.get("TZID"))
        at = datetime.datetime.strptime(value.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
        return at.replace(tzinfo=zone).astimezone(UTC), False
    except ValueError:
        return None


_DURATION = re.compile(
    r"^(?P<sign>[+-])?P(?:(?P<w>\d+)W)?(?:(?P<d>\d+)D)?"
    r"(?:T(?:(?P<h>\d+)H)?(?:(?P<m>\d+)M)?(?:(?P<s>\d+)S)?)?$"
)


def _duration(value: str) -> datetime.timedelta | None:
    found = _DURATION.match(value.strip())
    if not found:
        return None
    part = {key: int(number or 0) for key, number in found.groupdict().items() if key != "sign"}
    span = datetime.timedelta(
        weeks=part["w"], days=part["d"], hours=part["h"], minutes=part["m"], seconds=part["s"]
    )
    return -span if found.group("sign") == "-" else span


def _events(text: str) -> list[_Event]:
    found: list[_Event] = []
    current: _Event | None = None
    depth = 0  # Inside an alarm or another part of an occasion: passed over.
    seen_calendar = False
    for name, params, value in _lines(text):
        if name == "BEGIN":
            kind = value.strip().upper()
            if kind == "VCALENDAR":
                seen_calendar = True
            elif kind == "VEVENT" and current is None:
                current = _Event()
            elif current is not None:
                depth += 1
            continue
        if name == "END":
            kind = value.strip().upper()
            if current is not None and depth > 0:
                depth -= 1
            elif kind == "VEVENT" and current is not None:
                found.append(current)
                current = None
                if len(found) > MAX_ITEMS:
                    break
            continue
        if current is None or depth > 0:
            continue
        if name == "UID":
            current.uid = value.strip()[:300]
        elif name == "SUMMARY":
            current.title = _text(value)
        elif name == "STATUS":
            current.cancelled = value.strip().upper() == "CANCELLED"
        elif name == "DTSTART":
            moment = _moment(value, params)
            if moment is not None:
                current.start, current.all_day = moment
        elif name == "DTEND":
            moment = _moment(value, params)
            if moment is not None:
                current.end = moment[0]
        elif name == "DURATION":
            current.duration = _duration(value)
        elif name == "RRULE":
            current.rules.append(value.strip())
        elif name == "EXDATE":
            for one in value.split(","):
                moment = _moment(one, params)
                if moment is not None:
                    current.excluded.add(moment[0])
        elif name == "RECURRENCE-ID":
            moment = _moment(value, params)
            if moment is not None:
                current.stands_for = moment[0]
    if not seen_calendar:
        raise NotACalendar
    return found


def _repeats(
    event: _Event, start: datetime.datetime, since: datetime.datetime, until: datetime.datetime
) -> list[datetime.datetime]:
    dates: set[datetime.datetime] = set()
    for rule in event.rules:
        # An UNTIL given as a plain date or without a zone is read as UTC, as the start is.
        fixed = re.sub(
            r"UNTIL=(\d{8})(T\d{6})?(Z)?",
            lambda m: f"UNTIL={m.group(1)}{m.group(2) or 'T235959'}Z",
            rule,
        )
        try:
            laid = rrulestr(fixed, dtstart=start)
            for count, at in enumerate(laid.xafter(since, inc=True)):
                if at >= until or count >= MAX_REPEATS:
                    break
                dates.add(at)
        except (ValueError, TypeError, OverflowError):
            continue
    return sorted(dates)


def read(data: bytes, since: datetime.datetime, until: datetime.datetime) -> list[Occasion]:
    """The occasions of a calendar file that start in the window, oldest first.
    Raises `NotACalendar` for anything else."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    events = _events(text)
    # A changed date of a repeating occasion replaces the date the rule gives.
    replaced: dict[str, set[datetime.datetime]] = {}
    for event in events:
        if event.stands_for is not None and event.uid:
            replaced.setdefault(event.uid, set()).add(event.stands_for)
    found: list[Occasion] = []
    for event in events:
        if event.start is None or event.cancelled:
            continue
        length = event.duration
        if length is None and event.end is not None and event.end > event.start:
            length = event.end - event.start
        starts = [event.start]
        if event.rules and event.stands_for is None:
            skip = event.excluded | replaced.get(event.uid, set())
            starts = [at for at in _repeats(event, event.start, since, until) if at not in skip]
        for at in starts:
            if not since <= at < until:
                continue
            found.append(
                Occasion(
                    uid=event.uid,
                    starts_at=at,
                    ends_at=at + length if length else None,
                    all_day=event.all_day,
                    title=event.title,
                )
            )
    found.sort(key=lambda occasion: (occasion.starts_at, occasion.uid))
    return found[:MAX_ITEMS]
