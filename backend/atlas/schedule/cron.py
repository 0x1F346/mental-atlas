"""A small reader of five-field cron lines, in UTC: minute, hour, day of the month,
month, day of the week. Each field is `*`, a number, a list (`1,15`), a range
(`1-5`) or a step (`*/15`, `0-30/10`). Sunday is 0 or 7.

It answers one question: the first moment after a given one that a line names.
"""

import datetime
from dataclasses import dataclass

_RANGES = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
# How far ahead a line is searched before it is said to name no moment.
_HORIZON_DAYS = 366 * 8


class CronError(ValueError):
    """A line that cannot be read."""


@dataclass(frozen=True)
class Cron:
    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]
    # Whether the day of the month and the day of the week were each narrowed.
    days_given: bool
    weekdays_given: bool


def _field(text: str, low: int, high: int) -> frozenset[int]:
    found: set[int] = set()
    for part in text.split(","):
        body, _, step_text = part.partition("/")
        try:
            step = int(step_text) if step_text else 1
            if body == "*":
                first, last = low, high
            elif "-" in body:
                left, _, right = body.partition("-")
                first, last = int(left), int(right)
            else:
                first = int(body)
                last = high if step_text else first
        except ValueError as error:
            raise CronError("not a cron field") from error
        if step < 1 or first < low or last > high or first > last:
            raise CronError("a cron field out of range")
        found.update(range(first, last + 1, step))
    return frozenset(found)


def parse(line: str) -> Cron:
    parts = line.split()
    if len(parts) != 5 or len(line) > 100:
        raise CronError("a cron line has five fields")
    minutes, hours, days, months, weekdays = (
        _field(part, low, high) for part, (low, high) in zip(parts, _RANGES, strict=True)
    )
    return Cron(
        minutes=minutes,
        hours=hours,
        days=days,
        months=months,
        # 7 is Sunday too.
        weekdays=frozenset(day % 7 for day in weekdays),
        # As cron does: a field that starts with `*` (`*`, `*/2`) is not a narrowing.
        days_given=not parts[2].startswith("*"),
        weekdays_given=not parts[4].startswith("*"),
    )


def _day_matches(cron: Cron, day: datetime.date) -> bool:
    if day.month not in cron.months:
        return False
    on_day = day.day in cron.days
    # Python counts Monday as 0; cron counts Sunday as 0.
    on_weekday = (day.weekday() + 1) % 7 in cron.weekdays
    if cron.days_given and cron.weekdays_given:
        # As cron does: either is enough when both are narrowed.
        return on_day or on_weekday
    return on_day and on_weekday


def next_after(line: str, after: datetime.datetime) -> datetime.datetime:
    """The first moment a line names that is later than `after`, in UTC."""
    cron = parse(line)
    after = after.astimezone(datetime.UTC)
    day = after.date()
    for _ in range(_HORIZON_DAYS):
        if _day_matches(cron, day):
            for hour in sorted(cron.hours):
                for minute in sorted(cron.minutes):
                    at = datetime.datetime(
                        day.year, day.month, day.day, hour, minute, tzinfo=datetime.UTC
                    )
                    if at > after:
                        return at
        day += datetime.timedelta(days=1)
    raise CronError("a cron line that names no moment")
