"""A folder of written entries: `.txt` and `.md` files, one entry per file.

The entry's date is a `date:` line in front matter at the top of the file, or else the
first date in the file's name. A file with neither is left out and reported; no date
is guessed from when the file was last changed.

    ---
    date: 2026-01-12
    title: A hard week
    ---
    The text of the entry.

Front matter is not part of the entry's text. The title is the front matter's
`title:`, or else the first Markdown heading, or else the file's name without its
date. Each entry becomes an `archive` source unless another kind is asked for.
"""

import re
from collections.abc import Iterator
from pathlib import Path

from atlas.domain.generated.vocabulary import SourceKind
from atlas.importers.base import (
    EMPTY,
    NO_DATE,
    NOT_TEXT,
    TITLE_CHARS,
    Item,
    Skipped,
    date_in_name,
    files,
    key_of,
    parse_when,
)

SUFFIXES = frozenset({".txt", ".md", ".markdown"})
_FRONT = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_HEADING = re.compile(r"^#{1,6}[ \t]+(.+?)[ \t#]*$", re.MULTILINE)


def front_matter(raw: str) -> tuple[dict[str, str], str]:
    """The `key: value` lines of a leading front matter block, and the text after it."""
    match = _FRONT.match(raw.lstrip("﻿"))
    if match is None:
        return {}, raw.lstrip("﻿")
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        name, colon, value = line.partition(":")
        if colon and name.strip():
            fields[name.strip().lower()] = value.strip().strip("\"'")
    return fields, raw.lstrip("﻿")[match.end() :]


def read(path: Path, kind: SourceKind = SourceKind.ARCHIVE) -> Iterator[Item | Skipped]:
    for file in files(path, SUFFIXES):
        key = key_of(path, file)
        try:
            raw = file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            yield Skipped(key, NOT_TEXT)
            continue
        fields, text = front_matter(raw)
        text = text.strip()
        if not text:
            yield Skipped(key, EMPTY)
            continue
        named = date_in_name(file.stem)
        when = parse_when(fields["date"]) if fields.get("date") else None
        if when is None and named is not None:
            when = named[0]
        if when is None:
            yield Skipped(key, NO_DATE)
            continue
        heading = _HEADING.search(text)
        title = (
            fields.get("title")
            or (heading.group(1).strip() if heading else "")
            or (named[1] if named else file.stem)
            or f"Entry of {when.date().isoformat()}"
        )
        yield Item(key, title[:TITLE_CHARS], when, kind, text=text)
