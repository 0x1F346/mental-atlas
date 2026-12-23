"""Reading a calendar file (RFC 5545), as far as the timeline needs it.

Taken from each occasion: when it starts and ends, its title, and its repetition.
Everything else in the file (places, descriptions, guests, alarms) is passed over and
never stored. A repeating occasion is laid out over a window around now.
"""

import datetime
import io
import re
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dateutil.rrule import rrulestr
from dateutil.tz import tzical

UTC = datetime.UTC
MAX_ITEMS = 5000
MAX_TITLE_CHARS = 200
# A repeating occasion gives at most this many of its dates: the ones nearest now.
MAX_REPEATS = 800
# A rule is followed this many dates from its start and no further, so a rule that
# fires every second cannot hold the reader.
MAX_STEPS = 400_000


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
    # The zone the start's clock time was written in.
    zone: datetime.tzinfo = UTC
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


def _own_zones(text: str) -> dict[str, datetime.tzinfo]:
    """The zones a file defines for itself, by the name it gives them. Outlook and
    Exchange name a zone their own way ("W. Europe Standard Time") and say what it
    means in a VTIMEZONE part. Only the lines that carry the rule are passed on; a
    part that cannot be read is left out."""
    found: dict[str, datetime.tzinfo] = {}
    part: list[str] | None = None
    for name, _, value in _lines(text):
        value = value.strip()
        if name == "BEGIN" and value.upper() == "VTIMEZONE":
            part = ["BEGIN:VTIMEZONE"]
        elif part is None:
            continue
        elif name == "END" and value.upper() == "VTIMEZONE":
            part.append("END:VTIMEZONE")
            try:
                zones = tzical(io.StringIO("\r\n".join(part)))
                for key in list(zones.keys()):
                    zone = zones.get(key)
                    if zone is not None:
                        found[key] = zone
            except (ValueError, TypeError, OverflowError):
                pass
            part = None
        elif name in ("BEGIN", "END"):
            part.append(f"{name}:{value.upper()}")
        elif name in ("TZID", "DTSTART", "RRULE", "RDATE", "TZOFFSETFROM", "TZOFFSETTO"):
            part.append(f"{name}:{value}")
    return found


def _zone(name: str | None, own: dict[str, datetime.tzinfo]) -> datetime.tzinfo | None:
    """The zone a time was written in; None for a name nothing can place."""
    if not name:
        return UTC  # A time with no zone is read as UTC.
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return own.get(name)


def _moment(
    value: str, params: dict[str, str], own: dict[str, datetime.tzinfo]
) -> tuple[datetime.datetime, bool, datetime.tzinfo] | None:
    """A date or a date and time, in UTC; whether it was a plain date; and the zone its
    clock time was written in. None for a time in a zone nothing can place: read as
    UTC it would be shown hours off."""
    value = value.strip()
    try:
        if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", value):
            day = datetime.datetime.strptime(value[:8], "%Y%m%d").replace(tzinfo=UTC)
            return day, True, UTC
        zone = UTC if value.endswith("Z") else _zone(params.get("TZID"), own)
        if zone is None:
            return None
        at = datetime.datetime.strptime(value.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
        return at.replace(tzinfo=zone).astimezone(UTC), False, zone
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
    own = _own_zones(text) if "VTIMEZONE" in text.upper() else {}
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
            moment = _moment(value, params, own)
            if moment is not None:
                current.start, current.all_day, current.zone = moment
        elif name == "DTEND":
            moment = _moment(value, params, own)
            if moment is not None:
                current.end = moment[0]
        elif name == "DURATION":
            current.duration = _duration(value)
        elif name == "RRULE":
            current.rules.append(value.strip())
        elif name == "EXDATE":
            for one in value.split(","):
                moment = _moment(one, params, own)
                if moment is not None:
                    current.excluded.add(moment[0])
        elif name == "RECURRENCE-ID":
            moment = _moment(value, params, own)
            if moment is not None:
                current.stands_for = moment[0]
    if not seen_calendar:
        raise NotACalendar
    return found


def _repeats(
    event: _Event,
    start: datetime.datetime,
    since: datetime.datetime,
    until: datetime.datetime,
    now: datetime.datetime,
) -> list[datetime.datetime]:
    """The dates a repeating occasion's rules give in the window, in UTC.

    A rule is laid out on the clock of the occasion's own zone and each date is then
    turned to UTC: 18:00 stays 18:00 when the clocks change, and a weekday in the rule
    is the weekday there. Of an occasion that repeats often, the dates kept are the
    ones nearest `now`, before it and after it, not the oldest in the window."""
    local = start.astimezone(event.zone)
    dates: set[datetime.datetime] = set()
    for rule in event.rules:
        # An UNTIL given as a plain date or without a zone is read as UTC, as the start is.
        fixed = re.sub(
            r"UNTIL=(\d{8})(T\d{6})?(Z)?",
            lambda m: f"UNTIL={m.group(1)}{m.group(2) or 'T235959'}Z",
            rule,
        )
        past: deque[datetime.datetime] = deque(maxlen=MAX_REPEATS // 2)
        coming: list[datetime.datetime] = []
        try:
            for steps, laid in enumerate(rrulestr(fixed, dtstart=local)):
                at = laid.astimezone(UTC)
                if at >= until or steps >= MAX_STEPS:
                    break
                if at < since:
                    continue
                if at < now:
                    past.append(at)
                elif len(past) + len(coming) < MAX_REPEATS:
                    coming.append(at)
                else:
                    break
        except (ValueError, TypeError, OverflowError):
            pass
        dates.update(past, coming)
    return sorted(dates)


def read(
    data: bytes,
    since: datetime.datetime,
    until: datetime.datetime,
    now: datetime.datetime | None = None,
) -> list[Occasion]:
    """The occasions of a calendar file that start in the window, oldest first. `now`
    is where the dates of an occasion that repeats very often are gathered around;
    left out, they are counted from the start of the window. Raises `NotACalendar`
    for anything else."""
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
            laid = _repeats(event, event.start, since, until, now or since)
            starts = [at for at in laid if at not in skip]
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
