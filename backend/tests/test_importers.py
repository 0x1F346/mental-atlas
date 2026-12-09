"""The archive importers (M16-T1). Invented archives and fake providers only."""

import datetime
import json
import shutil
import uuid
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import select

from atlas.db.models import MediaFile, Segment, Source
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import SourceKind
from atlas.importers import audio_folder, claude_export, text_folder
from atlas.importers.__main__ import main
from atlas.importers.base import Item, Skipped, date_in_name
from atlas.importers.run import Choice, import_items
from atlas.pipeline import bulk
from atlas.pipeline.handlers import HANDLERS
from atlas.pipeline.runner import drain
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeExtractionBatches
from atlas.settings import REPO_ROOT, get_settings
from tests.conftest import make_user, run_pipeline

ARCHIVES = REPO_ROOT / "evals/fixtures/synthetic/archives"
TEXT = ARCHIVES / "text"
CLAUDE = ARCHIVES / "claude"
UTC = datetime.UTC


def split(found: list[Item | Skipped]) -> tuple[dict[str, Item], dict[str, str]]:
    items = {i.key: i for i in found if isinstance(i, Item)}
    skipped = {s.key: s.reason for s in found if isinstance(s, Skipped)}
    return items, skipped


def work(providers: Providers) -> None:
    drain(HANDLERS, providers, get_settings().model_copy(update={"batch_poll_seconds": 0.0}), 300)


def stored(user_id: uuid.UUID) -> list[Source]:
    with user_session(user_id) as session:
        found = list(session.scalars(select(Source).order_by(Source.occurred_at)))
        session.expunge_all()
        return found


# --- Reading each format ---


def test_a_date_is_read_from_a_file_name_in_three_spellings() -> None:
    noon = datetime.datetime(2026, 1, 12, 12, tzinfo=UTC)
    assert date_in_name("2026-01-12 A hard week") == (noon, "A hard week")
    assert date_in_name("session_2026_01_12") == (noon, "session")
    assert date_in_name("20260112-voice-note") == (noon, "voice-note")
    # Not a date, and not a real day.
    assert date_in_name("notes 12345678901") is None
    assert date_in_name("2026-02-30 impossible") is None
    assert date_in_name("undated thoughts") is None


def test_written_entries_take_their_date_from_front_matter_or_the_file_name() -> None:
    items, skipped = split(list(text_folder.read(TEXT)))

    assert skipped == {"undated thoughts.txt": "no_date"}
    week = items["2026-01-12 A hard week.md"]
    assert week.occurred_at == datetime.datetime(2026, 1, 12, 12, tzinfo=UTC)
    assert week.title == "A hard week" and week.kind is SourceKind.ARCHIVE
    assert week.text is not None and week.text.startswith("# A hard week")
    offsite = items["notes/the-offsite.md"]
    assert offsite.occurred_at == datetime.datetime(2026, 2, 3, 12, tzinfo=UTC)
    assert offsite.title == "Before the offsite"
    # Front matter is not part of what was written.
    assert offsite.text is not None and offsite.text.startswith("The offsite is next week")
    assert "date:" not in offsite.text and "---" not in offsite.text


def test_a_written_file_that_is_empty_or_not_text_is_left_out(tmp_path: Path) -> None:
    (tmp_path / "2026-03-01 blank.md").write_text("---\ndate: 2026-03-01\n---\n\n")
    (tmp_path / "2026-03-02 bytes.txt").write_bytes(b"\xff\xfe\x00invented")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "2026-03-03 unseen.md").write_text("Invented words.")
    (tmp_path / "2026-03-04 picture.png").write_bytes(b"not a text file")
    (tmp_path / "2026-03-05 timed.md").write_text(
        "---\ndate: 2026-03-05T21:30:00+01:00\n---\nInvented words."
    )

    items, skipped = split(list(text_folder.read(tmp_path, SourceKind.JOURNAL)))
    assert skipped == {"2026-03-01 blank.md": "empty", "2026-03-02 bytes.txt": "not_text"}
    (timed,) = items.values()
    assert timed.kind is SourceKind.JOURNAL and timed.title == "timed"
    assert timed.occurred_at.isoformat() == "2026-03-05T21:30:00+01:00"


def test_only_the_owners_words_are_read_from_a_claude_export() -> None:
    items, skipped = split(list(claude_export.read(CLAUDE)))

    assert skipped == {"00000000-0000-4000-8000-000000000003": "empty"}
    review = items["00000000-0000-4000-8000-000000000001"]
    assert review.title == "Talking through the review" and review.kind is SourceKind.ARCHIVE
    assert review.occurred_at == datetime.datetime(2026, 1, 20, 19, 4, 11, tzinfo=UTC)
    assert review.text is not None
    assert review.text.split("\n\n") == [
        "I have my performance review on Friday and I feel dread about it.",
        "My manager Dana has always been fair, but I still expect to be found out.",
    ]
    # Words that only the assistant wrote are nowhere in what is kept.
    unnamed = items["00000000-0000-4000-8000-000000000002"]
    assert unnamed.title == "Conversation of 2026-02-09"
    assert unnamed.text is not None and unnamed.text.startswith("I slept badly again")
    for item in items.values():
        assert item.text is not None
        assert "catastrophising" not in item.text and "Poor sleep" not in item.text


def test_a_claude_export_is_read_from_its_file_its_folder_or_its_zip(tmp_path: Path) -> None:
    packed = tmp_path / "export.zip"
    with zipfile.ZipFile(packed, "w") as archive:
        archive.write(CLAUDE / "conversations.json", "export/conversations.json")
    for path in (CLAUDE, CLAUDE / "conversations.json", packed):
        items, _ = split(list(claude_export.read(path)))
        assert len(items) == 2


def test_what_is_not_a_claude_export_is_refused_and_a_bad_conversation_is_left_out(
    tmp_path: Path,
) -> None:
    with pytest.raises(claude_export.NotAnExport):
        list(claude_export.read(tmp_path))
    (tmp_path / "conversations.json").write_text('{"not": "a list"}')
    with pytest.raises(claude_export.NotAnExport):
        list(claude_export.read(tmp_path))
    (tmp_path / "conversations.json").write_text(
        json.dumps(
            [
                "not a conversation",
                {"uuid": "a", "chat_messages": "not a list"},
                {"uuid": "b", "chat_messages": [{"sender": "human", "text": "Invented."}]},
                {
                    "uuid": "c",
                    "created_at": "2026-04-01T10:00:00Z",
                    "chat_messages": [{"sender": "human", "text": "Invented words."}],
                },
            ]
        )
    )
    items, skipped = split(list(claude_export.read(tmp_path)))
    assert set(items) == {"c"}
    assert skipped == {"conversation 1": "malformed", "conversation 2": "malformed", "b": "no_date"}


def recordings(tmp_path: Path, audio_bytes: bytes) -> Path:
    folder = tmp_path / "recordings"
    folder.mkdir()
    (folder / "2026-01-12 session.wav").write_bytes(audio_bytes)
    (folder / "no date.wav").write_bytes(audio_bytes + b"\x00")
    (folder / "readme.txt").write_text("Not a recording.")
    return folder


def test_recordings_take_their_date_and_title_from_the_file_name(
    tmp_path: Path, audio_bytes: bytes
) -> None:
    folder = recordings(tmp_path, audio_bytes)
    items, skipped = split(list(audio_folder.read(folder, SourceKind.VOICE_NOTE)))

    assert skipped == {"no date.wav": "no_date"}
    (item,) = items.values()
    assert item.title == "session" and item.kind is SourceKind.VOICE_NOTE
    assert item.content_type == "audio/wav" and item.file == folder / "2026-01-12 session.wav"
    assert item.text is None


# --- Making sources ---


def test_imported_entries_become_sources_and_reach_the_atlas_through_batches(
    providers: Providers,
) -> None:
    user_id = make_user()
    report = import_items(user_id, providers.blobs, text_folder.read(TEXT), importer="text")

    assert len(report.created) == 2 and report.duplicates == 0
    assert [s.reason for s in report.skipped] == ["no_date"]
    assert report.first is not None and report.first.date() == datetime.date(2026, 1, 12)
    assert report.last is not None and report.last.date() == datetime.date(2026, 2, 3)
    first, second = stored(user_id)
    assert (first.kind, first.title) == ("archive", "A hard week")
    assert first.metadata_["import"] == {"importer": "text", "key": "2026-01-12 A hard week.md"}
    assert bulk.wanted(first) and bulk.wanted(second)

    work(providers)
    assert [source.status for source in stored(user_id)] == ["ready", "ready"]
    fake = providers.batches
    assert isinstance(fake, FakeExtractionBatches) and fake.submitted
    with user_session(user_id) as session:
        texts = list(session.scalars(select(Segment.text).where(Segment.source_id == second.id)))
    assert texts[0].startswith("The offsite is next week")


def test_importing_the_same_archive_twice_makes_nothing_new(providers: Providers) -> None:
    user_id = make_user()
    import_items(user_id, providers.blobs, claude_export.read(CLAUDE), importer="claude")
    again = import_items(user_id, providers.blobs, claude_export.read(CLAUDE), importer="claude")

    assert again.created == [] and again.duplicates == 2
    assert len(stored(user_id)) == 2


def test_an_imported_conversation_holds_no_word_of_the_assistant(providers: Providers) -> None:
    user_id = make_user()
    import_items(
        user_id, providers.blobs, claude_export.read(CLAUDE), importer="claude", in_bulk=False
    )
    run_pipeline(providers)

    sources = stored(user_id)
    assert [s.status for s in sources] == ["ready", "ready"] and not bulk.wanted(sources[0])
    with user_session(user_id) as session:
        segments = list(session.scalars(select(Segment.text)))
        keys = list(session.scalars(select(MediaFile.storage_key)))
    assert len(segments) == 3
    kept = " ".join(segments) + " ".join(providers.blobs.get(key).decode() for key in keys)
    assert "catastrophising" not in kept and "Poor sleep" not in kept


def test_an_imported_recording_is_stored_and_goes_the_way_of_an_upload(
    providers: Providers, tmp_path: Path, audio_bytes: bytes
) -> None:
    user_id = make_user()
    folder = recordings(tmp_path, audio_bytes)
    report = import_items(
        user_id, providers.blobs, audio_folder.read(folder), importer="audio", in_bulk=False
    )
    assert len(report.created) == 1 and [s.reason for s in report.skipped] == ["no_date"]
    (source,) = stored(user_id)
    assert source.kind == "therapy_session" and source.title == "session"
    with user_session(user_id) as session:
        media = session.scalars(select(MediaFile).where(MediaFile.role == "original")).one()
        assert media.bytes == len(audio_bytes) and media.mime_type == "audio/wav"
        assert providers.blobs.get(media.storage_key) == audio_bytes

    run_pipeline(providers)
    (source,) = stored(user_id)
    assert source.status in ("ready", "needs_speaker_check")
    with user_session(user_id) as session:
        assert session.scalars(select(Segment.id)).first() is not None

    # The same recording under another name is still the same recording.
    shutil.copy(folder / "2026-01-12 session.wav", folder / "2026-01-13 copy.wav")
    again = import_items(user_id, providers.blobs, audio_folder.read(folder), importer="audio")
    assert again.created == [] and again.duplicates == 2


def test_a_dry_run_stores_nothing_and_the_owners_choice_narrows_an_import(
    providers: Providers,
) -> None:
    user_id = make_user()
    dry = import_items(
        user_id, providers.blobs, text_folder.read(TEXT), importer="text", dry_run=True
    )
    assert len(dry.created) == 2 and stored(user_id) == []

    since = Choice(since=datetime.date(2026, 2, 1))
    late = import_items(
        user_id, providers.blobs, text_folder.read(TEXT), importer="text", choice=since
    )
    assert len(late.created) == 1 and late.filtered == 1
    titled = Choice(until=datetime.date(2026, 1, 31), title="HARD")
    early = import_items(
        user_id, providers.blobs, text_folder.read(TEXT), importer="text", choice=titled
    )
    assert len(early.created) == 1 and early.filtered == 1
    assert [s.title for s in stored(user_id)] == ["A hard week", "Before the offsite"]


# --- The command ---


def test_the_command_imports_for_the_named_user_and_prints_no_title_or_text(
    providers: Providers, capsys: pytest.CaptureFixture[str]
) -> None:
    email = f"owner-{uuid.uuid4().hex[:10]}@example.com"
    user_id = make_user(email)

    assert main(["text", str(TEXT), "--email", email, "--dry-run"]) == 0
    printed = capsys.readouterr().out
    assert "would import: 2" in printed and "dated: 2026-01-12 to 2026-02-03" in printed
    assert "no_date: undated thoughts.txt" in printed
    assert stored(user_id) == []

    assert main(["claude", str(CLAUDE), "--email", email, "--direct"]) == 0
    printed = capsys.readouterr().out
    assert "imported: 2" in printed and "could not be imported: 1" in printed
    assert "empty: 00000000-0000-4000-8000-000000000003" in printed
    assert "Talking through" not in printed and "dread" not in printed
    sources = stored(user_id)
    assert len(sources) == 2 and not bulk.wanted(sources[0])


def test_the_command_refuses_what_it_cannot_do(
    providers: Providers, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    email = f"owner-{uuid.uuid4().hex[:10]}@example.com"
    make_user(email)
    assert main(["text", str(tmp_path / "missing"), "--email", email]) == 1
    assert main(["text", str(TEXT), "--email", "nobody@example.com"]) == 1
    assert main(["text", str(TEXT), "--email", email, "--kind", "chat"]) == 1
    assert main(["audio", str(TEXT), "--email", email, "--kind", "journal"]) == 1
    assert main(["claude", str(CLAUDE), "--email", email, "--kind", "journal"]) == 1
    assert main(["claude", str(tmp_path), "--email", email]) == 1
    assert "conversations.json" in capsys.readouterr().err
