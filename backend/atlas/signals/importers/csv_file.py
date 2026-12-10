"""A CSV file of the owner's own: one row a value.

The first row names the columns. Needed: a time (`at`, `date`, `time`, `datetime`
or `timestamp`) and a `value`. A `series` (or `name`, `type`, `measure`) column says
which measure a row belongs to; without it every row goes to the series named when
the file was sent. A `unit` column is taken when present. A date without a time of
day is placed at noon UTC; a time without a zone is taken as UTC. A `date` column
beside a `time` column is read as one moment. A row that cannot be read is passed
over.

A comma in a number is read the way the file uses it: "12,345" is twelve thousand,
unless another value of the file ("4,2") shows that it writes decimals with a comma.
"""

import csv
import datetime
import math
import re
from collections.abc import Iterator
from pathlib import Path

from atlas.importers.base import parse_when
from atlas.signals.importers.apple_health import FLOW, MEASURES, SLEEP
from atlas.signals.importers.base import Reading, Unreadable

TIME_COLUMNS = ("at", "datetime", "timestamp", "date", "time")
SERIES_COLUMNS = ("series", "name", "type", "measure")
MAX_ROWS = 2_000_000
# The fixed words a row may use for a measure the app knows.
KNOWN = {measure.key: measure for measure in (*MEASURES.values(), SLEEP, FLOW)}


# "1,234" or "12,345,678": a comma that could be marking thousands.
_GROUPED = re.compile(r"^[+-]?[1-9]\d{0,2}(?:,\d{3})+$")
_CLOCK = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*(am|pm|a\.m\.|p\.m\.)?$")


def _number(text: str, decimal_comma: bool = False) -> float | None:
    """A value as the file writes it. `decimal_comma` says the file is known to write
    its decimals with a comma."""
    cleaned = text.strip().replace(" ", "")
    if "," in cleaned and "." in cleaned:
        # Both marks: the one written last is the decimal mark ("4,200.5", "4.200,5").
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif cleaned.count(",") == 1 and (decimal_comma or not _GROUPED.match(cleaned)):
        # "4,2" is 4.2. "12,345" is twelve thousand, unless the file's other values
        # show that it writes decimals with a comma.
        cleaned = cleaned.replace(",", ".")
    else:
        cleaned = cleaned.replace(",", "")
    try:
        number = float(cleaned)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _decimal_comma(rows: Iterator[list[str]]) -> bool:
    """Whether the file writes decimals with a comma: some value of it has a comma that
    cannot be marking thousands ("4,2", "0,125")."""
    header = [cell.strip().lower() for cell in next(rows, [])]
    if "value" not in header:
        return False
    value_at = header.index("value")
    for count, row in enumerate(rows):
        if count >= MAX_ROWS:
            break
        cell = row[value_at].strip().replace(" ", "") if value_at < len(row) else ""
        if cell.count(",") == 1 and "." not in cell and not _GROUPED.match(cell):
            return True
    return False


def _clock(text: str) -> datetime.time | None:
    """A time of day as a file writes it: 8:05, 08:05:30, 8:05 pm."""
    found = _CLOCK.match(text.strip().lower())
    if not found:
        return None
    hour, minute, second = int(found[1]), int(found[2]), int(found[3] or 0)
    half = (found[4] or "").replace(".", "")
    if half:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if half == "pm" else 0)
    try:
        return datetime.time(hour, minute, second)
    except ValueError:
        return None


def _moment(day: str, clock: str) -> datetime.datetime | None:
    """The moment of a row whose day and time of day are in two columns. A time that
    cannot be read leaves the row out: placed at noon, it would take the place of
    another reading of that day."""
    at = parse_when(day)
    clock = clock.strip()
    if at is None or not clock or len(day.strip().strip("\"'")) > 10:
        return at
    if len(clock) > 10:
        return parse_when(clock)
    time = _clock(clock)
    if time is None:
        return None
    return at.replace(hour=time.hour, minute=time.minute, second=time.second, microsecond=0)


class CsvImporter:
    name = "csv"

    def read(self, path: Path, series_name: str | None = None) -> Iterator[Reading]:
        try:
            # Read twice: once to learn how the file writes a number, once for its rows.
            with path.open(newline="", encoding="utf-8-sig") as handle:
                decimal_comma = _decimal_comma(csv.reader(handle))
            with path.open(newline="", encoding="utf-8-sig") as handle:
                yield from self._rows(csv.reader(handle), series_name, decimal_comma)
        except (UnicodeDecodeError, csv.Error) as error:
            raise Unreadable("not_a_csv_file") from error

    def _rows(
        self, rows: Iterator[list[str]], series_name: str | None, decimal_comma: bool
    ) -> Iterator[Reading]:
        header = [cell.strip().lower() for cell in next(rows, [])]
        time_at = next((header.index(name) for name in TIME_COLUMNS if name in header), None)
        if time_at is None or "value" not in header:
            raise Unreadable("csv_needs_time_and_value")
        # A file that keeps the day and the time of day apart: the two make one moment.
        apart = header[time_at] == "date" and "time" in header
        clock_at = header.index("time") if apart else None
        value_at = header.index("value")
        series_at = next((header.index(name) for name in SERIES_COLUMNS if name in header), None)
        unit_at = header.index("unit") if "unit" in header else None
        fallback = " ".join((series_name or "").split())
        if series_at is None and not fallback:
            raise Unreadable("csv_needs_series")
        for count, row in enumerate(rows):
            if count >= MAX_ROWS:
                raise Unreadable("file_too_large")

            def cell(index: int | None, row: list[str] = row) -> str:
                return row[index].strip() if index is not None and index < len(row) else ""

            at = _moment(cell(time_at), cell(clock_at))
            value = _number(cell(value_at), decimal_comma)
            name = " ".join(cell(series_at).split()) or fallback
            if at is None or value is None or not name:
                continue
            known = KNOWN.get(name.lower().replace(" ", "_"))
            if known is not None:
                yield Reading(known.key, known.name, cell(unit_at) or known.unit, at, value)
            else:
                yield Reading(None, name, cell(unit_at), at, value)
