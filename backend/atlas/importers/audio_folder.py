"""A folder of recordings, one source per file, with the date in the file's name.

    2026-01-12 session.m4a        20260203_voice_note.mp3

A file with no date in its name is left out and reported. The title is the name
without its date. Every recording of one run is of one kind, which the owner names:
a therapy session (two voices expected, or three when the owner says so) or a voice
note (one). They are not stored
as `archive`, because what kind a recording is decides how its voices are read.
"""

import mimetypes
from collections.abc import Iterator
from pathlib import Path

from atlas.domain.generated.vocabulary import SourceKind
from atlas.importers.base import NO_DATE, TITLE_CHARS, Item, Skipped, date_in_name, files, key_of

# The types an upload accepts are audio/* and video/*; these are the usual files.
TYPES = {
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
    ".webm": "audio/webm",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
}
KINDS = (SourceKind.THERAPY_SESSION, SourceKind.VOICE_NOTE)


def read(
    path: Path, kind: SourceKind = SourceKind.THERAPY_SESSION, voices: int | None = None
) -> Iterator[Item | Skipped]:
    for file in files(path, frozenset(TYPES)):
        key = key_of(path, file)
        named = date_in_name(file.stem)
        if named is None:
            yield Skipped(key, NO_DATE)
            continue
        when, rest = named
        title = rest or f"Recording of {when.date().isoformat()}"
        content_type = TYPES.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0]
        yield Item(
            key,
            title[:TITLE_CHARS],
            when,
            kind,
            file=file,
            content_type=content_type,
            voices=voices,
        )
