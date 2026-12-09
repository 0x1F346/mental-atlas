"""What an importer yields, and how a date is read from a file's name."""

import datetime
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from atlas.domain.generated.vocabulary import SourceKind

# Why an item was left out. Codes only: they are shown to the owner beside the item's key.
EMPTY = "empty"
NO_DATE = "no_date"
NOT_TEXT = "not_text"
MALFORMED = "malformed"

TITLE_CHARS = 200
_DASHED = re.compile(r"(?<!\d)(\d{4})[-_.](\d{2})[-_.](\d{2})(?!\d)")
_COMPACT = re.compile(r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)")


@dataclass(frozen=True)
class Item:
    """One thing to become a source. Exactly one of `text` and `file` is set."""

    # Where it came from, for the owner: a file's path inside the archive, or an id.
    key: str
    title: str
    occurred_at: datetime.datetime
    kind: SourceKind
    text: str | None = None
    file: Path | None = None
    content_type: str | None = None
    # How many voices a recording has, when it is not what its kind implies.
    voices: int | None = None


@dataclass(frozen=True)
class Skipped:
    key: str
    reason: str


class Importer(Protocol):
    def __call__(self, path: Path) -> Iterator[Item | Skipped]: ...


def at_noon(day: datetime.date) -> datetime.datetime:
    """A date with no time of day is placed at noon UTC, so that it stays the same
    calendar day wherever it is read."""
    return datetime.datetime(day.year, day.month, day.day, 12, tzinfo=datetime.UTC)


def parse_when(value: str) -> datetime.datetime | None:
    """A date, or a date and time, in ISO form. A time without a zone is taken as UTC."""
    value = value.strip().strip("\"'")
    try:
        if len(value) <= 10:
            return at_noon(datetime.date.fromisoformat(value))
        when = datetime.datetime.fromisoformat(value)
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=datetime.UTC)


def date_in_name(name: str) -> tuple[datetime.datetime, str] | None:
    """The first real date in a file's name (2026-01-12, 2026_01_12, 20260112), and the
    name without it."""
    for pattern in (_DASHED, _COMPACT):
        for match in pattern.finditer(name):
            try:
                day = datetime.date(*(int(part) for part in match.groups()))
            except ValueError:
                continue
            rest = (name[: match.start()] + " " + name[match.end() :]).strip(" -_.")
            return at_noon(day), re.sub(r"\s+", " ", rest.replace("_", " "))
    return None


def files(root: Path, suffixes: frozenset[str]) -> list[Path]:
    """Every file under `root` with one of the suffixes, in a stable order. Hidden files
    and folders are left out."""
    if root.is_file():
        return [root] if root.suffix.lower() in suffixes else []
    found = [
        path
        for path in root.rglob("*")
        if path.is_file()
        and path.suffix.lower() in suffixes
        and not any(part.startswith(".") for part in path.relative_to(root).parts)
    ]
    return sorted(found)


def key_of(root: Path, path: Path) -> str:
    return path.name if root.is_file() else path.relative_to(root).as_posix()
