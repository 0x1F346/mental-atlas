"""A CSV file of the owner's own: one row a value.

The first row names the columns. Needed: a time (`at`, `date`, `time`, `datetime`
or `timestamp`) and a `value`. A `series` (or `name`, `type`, `measure`) column says
which measure a row belongs to; without it every row goes to the series named when
the file was sent. A `unit` column is taken when present. A date without a time of
day is placed at noon UTC; a time without a zone is taken as UTC. A row that cannot
be read is passed over.
"""

import csv
import math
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


def _number(text: str) -> float | None:
    cleaned = text.strip().replace(" ", "")
    # "4,2" is 4.2 where a comma is the decimal mark; "4,200.5" keeps its point.
    if "," in cleaned and "." not in cleaned and cleaned.count(",") == 1:
        cleaned = cleaned.replace(",", ".")
    else:
        cleaned = cleaned.replace(",", "")
    try:
        number = float(cleaned)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


class CsvImporter:
    name = "csv"

    def read(self, path: Path, series_name: str | None = None) -> Iterator[Reading]:
        try:
            with path.open(newline="", encoding="utf-8-sig") as handle:
                yield from self._rows(csv.reader(handle), series_name)
        except (UnicodeDecodeError, csv.Error) as error:
            raise Unreadable("not_a_csv_file") from error

    def _rows(self, rows: Iterator[list[str]], series_name: str | None) -> Iterator[Reading]:
        header = [cell.strip().lower() for cell in next(rows, [])]
        time_at = next((header.index(name) for name in TIME_COLUMNS if name in header), None)
        if time_at is None or "value" not in header:
            raise Unreadable("csv_needs_time_and_value")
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

            at = parse_when(cell(time_at))
            value = _number(cell(value_at))
            name = " ".join(cell(series_at).split()) or fallback
            if at is None or value is None or not name:
                continue
            known = KNOWN.get(name.lower().replace(" ", "_"))
            if known is not None:
                yield Reading(known.key, known.name, cell(unit_at) or known.unit, at, value)
            else:
                yield Reading(None, name, cell(unit_at), at, value)
