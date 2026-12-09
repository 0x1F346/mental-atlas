"""Import an archive. Run by the owner, on their own machine, through `make import`.

    python -m atlas.importers text PATH      a folder of .txt and .md entries
    python -m atlas.importers audio PATH     a folder of recordings
    python -m atlas.importers claude PATH    a claude.ai export (conversations.json)

    --dry-run       read the archive and print what would be imported; store nothing
    --direct        extract at once at the full price; the default is bulk extraction
                    through the provider's batch interface (half price, within a day)
    --kind KIND     text: archive (default) or journal; audio: therapy_session
                    (default) or voice_note
    --voices N      audio: how many voices each recording has, up to 3, when it is not
                    what the kind implies (a session with a third person is 3)
    --since DATE, --until DATE, --title WORDS
                    take only the items dated in that range, or titled with those words
    --email EMAIL   the user to import for (default: the seeded user)

Every imported source goes through the pipeline and, while review is on for its kind,
waits in the review window. Importing the same archive twice makes nothing new.
What is printed: counts, a date range, and for each item left out its file name or
id and a reason. Never a title or a word of text.
"""

import argparse
import datetime
import sys
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, text

from atlas.domain.generated.vocabulary import SourceKind
from atlas.importers import audio_folder, claude_export, text_folder
from atlas.importers.base import Item, Skipped
from atlas.importers.run import Choice, Report, import_items
from atlas.pipeline.ingest import MAX_VOICES
from atlas.providers.registry import get_providers
from atlas.settings import get_settings

TEXT_KINDS = (SourceKind.ARCHIVE, SourceKind.JOURNAL)


def items(
    fmt: str, path: Path, kind: str | None, voices: int | None = None
) -> Iterator[Item | Skipped]:
    if voices is not None and fmt != "audio":
        raise ValueError("voices goes with recordings")
    if fmt == "text":
        chosen = SourceKind(kind) if kind else SourceKind.ARCHIVE
        if chosen not in TEXT_KINDS:
            raise ValueError("text is imported as archive or journal")
        return text_folder.read(path, chosen)
    if fmt == "audio":
        chosen = SourceKind(kind) if kind else SourceKind.THERAPY_SESSION
        if chosen not in audio_folder.KINDS:
            raise ValueError("audio is imported as therapy_session or voice_note")
        return audio_folder.read(path, chosen, voices)
    if kind:
        raise ValueError("a claude.ai export is always imported as archive")
    return claude_export.read(path)


def render(report: Report, dry_run: bool) -> str:
    verb = "would import" if dry_run else "imported"
    lines = [
        f"{verb}: {len(report.created)}",
        f"already there: {report.duplicates}",
        f"left out by your dates or title: {report.filtered}",
        f"could not be imported: {len(report.skipped)}",
    ]
    if report.first is not None and report.last is not None:
        lines.insert(1, f"dated: {report.first.date()} to {report.last.date()}")
    lines += [f"  {skipped.reason}: {skipped.key}" for skipped in report.skipped]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m atlas.importers", description=__doc__)
    parser.add_argument("format", choices=["text", "audio", "claude"])
    parser.add_argument("path", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--direct", action="store_true")
    parser.add_argument("--kind", default=None)
    parser.add_argument("--voices", type=int, choices=range(1, MAX_VOICES + 1), default=None)
    parser.add_argument("--since", type=datetime.date.fromisoformat, default=None)
    parser.add_argument("--until", type=datetime.date.fromisoformat, default=None)
    parser.add_argument("--title", default=None)
    parser.add_argument("--email", default=None)
    args = parser.parse_args(argv)

    if not args.path.exists():
        sys.stderr.write("no such file or folder\n")
        return 1
    try:
        found = items(args.format, args.path, args.kind, args.voices)
    except ValueError as error:
        sys.stderr.write(f"{error}\n")
        return 1

    settings = get_settings()
    engine = create_engine(settings.database_owner_url.get_secret_value())
    with engine.connect() as connection:
        user_id = connection.execute(
            text("SELECT id FROM users WHERE email = :email"),
            {"email": (args.email or settings.seed_user_email).lower()},
        ).scalar()
    engine.dispose()
    if user_id is None:
        sys.stderr.write("no such user\n")
        return 1
    try:
        report = import_items(
            user_id,
            get_providers().blobs,
            found,
            importer=args.format,
            in_bulk=not args.direct,
            choice=Choice(args.since, args.until, args.title),
            dry_run=args.dry_run,
        )
    except claude_export.NotAnExport as error:
        sys.stderr.write(f"{error}\n")
        return 1
    sys.stdout.write(render(report, args.dry_run))
    return 0


if __name__ == "__main__":
    sys.exit(main())
