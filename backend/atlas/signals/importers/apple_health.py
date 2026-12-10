"""The Apple Health export: `export.xml`, alone or inside the zip the phone makes.

The file is read as a stream, one record at a time, so its size does not matter.
Only the measures listed in `MEASURES` are taken; every other record is passed over.
A measure recorded many times a day (steps, heart rate) becomes one value a day: the
day's total or the day's average, which is what the Health app itself shows. A day
is the day on the clock the record was made with. Sleep is the hours marked asleep,
counted to the day they ended on.
"""

import datetime
import math
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from xml.etree.ElementTree import ParseError, iterparse
from xml.parsers import expat

from atlas.signals.importers.base import Reading, Unreadable, noon

SUM, MEAN, EACH = "sum", "mean", "each"
# The unpacked export is refused beyond this: a zip can hold far more than it weighs.
MAX_XML_BYTES = 8_000_000_000
CHUNK = 1 << 20


@dataclass(frozen=True)
class Measure:
    key: str
    name: str
    # How a day's records become one value; `each` keeps every record as it is.
    how: str
    # The unit when the file names none.
    unit: str = ""


MEASURES: dict[str, Measure] = {
    "HKQuantityTypeIdentifierStepCount": Measure("steps", "Steps", SUM, "count"),
    "HKQuantityTypeIdentifierDistanceWalkingRunning": Measure(
        "walking_distance", "Walking and running distance", SUM
    ),
    "HKQuantityTypeIdentifierActiveEnergyBurned": Measure("active_energy", "Active energy", SUM),
    "HKQuantityTypeIdentifierAppleExerciseTime": Measure(
        "exercise_minutes", "Exercise", SUM, "min"
    ),
    "HKQuantityTypeIdentifierHeartRate": Measure("heart_rate", "Heart rate", MEAN, "count/min"),
    "HKQuantityTypeIdentifierRestingHeartRate": Measure(
        "resting_heart_rate", "Resting heart rate", MEAN, "count/min"
    ),
    "HKQuantityTypeIdentifierHeartRateVariabilitySDNN": Measure(
        "heart_rate_variability", "Heart rate variability", MEAN, "ms"
    ),
    "HKQuantityTypeIdentifierBodyMass": Measure("weight", "Weight", EACH),
}
SLEEP_TYPE = "HKCategoryTypeIdentifierSleepAnalysis"
SLEEP = Measure("sleep_hours", "Sleep", SUM, "h")
FLOW_TYPE = "HKCategoryTypeIdentifierMenstrualFlow"
FLOW = Measure("cycle_flow", "Cycle: days with flow", EACH, "day")
_NO_FLOW = "HKCategoryValueMenstrualFlowNone"


@dataclass
class _Day:
    total: float = 0.0
    count: int = 0
    zone: datetime.tzinfo | None = None


def _when(value: str | None) -> datetime.datetime | None:
    """`2027-01-05 08:10:00 +0100`, as the export writes a moment."""
    if not value:
        return None
    try:
        return datetime.datetime.strptime(value, "%Y-%m-%d %H:%M:%S %z")
    except ValueError:
        return None


def _number(value: str | None) -> float | None:
    try:
        number = float(value) if value is not None else None
    except ValueError:
        return None
    return number if number is not None and math.isfinite(number) else None


def _xml(path: Path, workdir: Path) -> Path:
    """The export's XML: the file itself, or `export.xml` taken out of the zip."""
    if not zipfile.is_zipfile(path):
        return path
    with zipfile.ZipFile(path) as archive:
        names = [name for name in archive.namelist() if name.rsplit("/", 1)[-1] == "export.xml"]
        if not names:
            raise Unreadable("no_export_in_zip")
        if archive.getinfo(names[0]).file_size > MAX_XML_BYTES:
            raise Unreadable("file_too_large")
        target = workdir / "export.xml"
        written = 0
        with archive.open(names[0]) as packed, target.open("wb") as out:
            while chunk := packed.read(CHUNK):
                written += len(chunk)
                if written > MAX_XML_BYTES:
                    raise Unreadable("file_too_large")
                out.write(chunk)
        return target


class AppleHealthImporter:
    name = "apple_health"

    def read(self, path: Path, series_name: str | None = None) -> Iterator[Reading]:
        # The parser must be one that stops an entity from growing without end.
        if expat.version_info < (2, 4, 1):
            raise Unreadable("xml_parser_too_old")
        try:
            yield from self._read(_xml(path, path.parent))
        except (ParseError, zipfile.BadZipFile) as error:
            raise Unreadable("not_a_health_export") from error

    def _read(self, path: Path) -> Iterator[Reading]:
        # The measures that become one value a day, by measure and day.
        days: dict[tuple[str, datetime.date], _Day] = {}
        units: dict[str, str] = {}
        seen_root = False
        for event, element in iterparse(path, events=("start", "end")):
            if event == "start":
                if not seen_root:
                    seen_root = True
                    if element.tag != "HealthData":
                        raise Unreadable("not_a_health_export")
                continue
            if element.tag != "Record":
                # Workouts, summaries and the rest: passed over, and let go of.
                if element.tag not in ("MetadataEntry", "HealthData"):
                    element.clear()
                continue
            kind = element.get("type", "")
            start, end = _when(element.get("startDate")), _when(element.get("endDate"))
            if kind == SLEEP_TYPE:
                asleep = "Asleep" in element.get("value", "")
                if asleep and start is not None and end is not None and end > start:
                    night = days.setdefault((SLEEP.key, end.date()), _Day(zone=end.tzinfo))
                    night.total += (end - start).total_seconds() / 3600
            elif kind == FLOW_TYPE:
                if start is not None and element.get("value") != _NO_FLOW:
                    days.setdefault((FLOW.key, start.date()), _Day(1.0, 1, start.tzinfo))
            elif kind in MEASURES and start is not None:
                measure = MEASURES[kind]
                value = _number(element.get("value"))
                if value is not None:
                    units.setdefault(measure.key, element.get("unit") or measure.unit)
                    if measure.how == EACH:
                        yield Reading(measure.key, measure.name, units[measure.key], start, value)
                    else:
                        day = days.setdefault((measure.key, start.date()), _Day(zone=start.tzinfo))
                        day.total += value
                        day.count += 1
            element.clear()
        if not seen_root:
            raise Unreadable("not_a_health_export")
        by_key = {measure.key: measure for measure in (*MEASURES.values(), SLEEP, FLOW)}
        for (key, date), found in sorted(days.items(), key=lambda item: item[0]):
            measure = by_key[key]
            value = (
                found.total / found.count if measure.how == MEAN and found.count else found.total
            )
            yield Reading(
                key,
                measure.name,
                units.get(key, measure.unit),
                noon(date, found.zone),
                round(value, 4),
            )
