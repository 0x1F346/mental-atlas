"""What a signal importer is (M22-T2; plan v2 section 6B).

An importer reads one file of the owner's and yields readings. It is plain code: it
copies what the file says, and where a file holds many small records of one day it
adds them up or averages them, as the file's own app does. It infers nothing and
asks no model (rule 15).
"""

import datetime
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class Reading:
    """One value of one measure at one moment.

    `key` is set for a measure the app knows by a fixed word ("steps"). Without it the
    series is found by `name`, which is the owner's own word for it."""

    key: str | None
    name: str
    unit: str
    at: datetime.datetime
    value: float


class Unreadable(Exception):
    """The file is not what the importer reads. Carries a code, never content."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class SignalImporter(Protocol):
    name: str

    def read(self, path: Path, series_name: str | None = None) -> Iterator[Reading]:
        """The readings of the file at `path`. `series_name` names the series for a
        file that does not say which measure it holds."""
        ...


def noon(day: datetime.date, zone: datetime.tzinfo | None = None) -> datetime.datetime:
    """A value for a whole day is placed at noon of that day."""
    return datetime.datetime(day.year, day.month, day.day, 12, tzinfo=zone or datetime.UTC)
