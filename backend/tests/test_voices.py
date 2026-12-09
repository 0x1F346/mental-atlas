"""A third voice in a recording (M16-T4). Invented voices and fake providers only."""

import datetime
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import Segment, Source, Speaker
from atlas.db.session import user_session
from atlas.domain import rules
from atlas.domain.generated.vocabulary import (
    EvidenceBasis,
    EvidenceStance,
    SourceKind,
    SpeakerRole,
    Status,
)
from atlas.importers import audio_folder
from atlas.importers.__main__ import main
from atlas.importers.run import import_items
from atlas.pipeline import sources
from atlas.pipeline.ingest import expected_speakers
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeTranscriber
from tests.conftest import make_user, run_pipeline

API = "/api/v1"
WHEN = datetime.datetime(2026, 3, 2, 18, tzinfo=datetime.UTC)
SESSION = {
    "kind": "therapy_session",
    "title": "Invented joint session",
    "occurred_at": "2026-03-02T18:00:00Z",
    "content_type": "audio/wav",
}
# A therapist, the owner and the owner's partner. Every word is invented.
THREE_VOICES = [
    ("speaker_0", "How has the week been for the two of you? What stood out?"),
    ("speaker_1", "I felt a lot of dread before we talked about the move."),
    ("speaker_2", "I noticed that he goes quiet whenever the move comes up."),
    ("speaker_0", "What happens for you when it goes quiet? Does it feel familiar?"),
    ("speaker_1", "I want to stop avoiding it and say what I am afraid of."),
    ("speaker_2", "I would like us to plan the move together this month."),
]


def upload(
    user_id: uuid.UUID, providers: Providers, data: bytes, tmp_path: Path, voices: int | None
) -> uuid.UUID:
    with user_session(user_id) as session:
        source, media = sources.create_source(
            session,
            user_id,
            kind=SourceKind.THERAPY_SESSION,
            title="Invented joint session",
            occurred_at=WHEN,
            expected_names=[],
            mime_type="audio/wav",
        )
        sources.set_voices(source, voices)
        providers.blobs.put(media.storage_key, data, "audio/wav")
        sources.complete_upload(session, source, providers.blobs, tmp_path)
        return source.id


def test_the_number_of_voices_is_what_the_owner_said_or_what_the_kind_implies() -> None:
    session_of_two = Source(kind="therapy_session", metadata_={})
    note = Source(kind="voice_note", metadata_={})
    written = Source(kind="journal", metadata_={})
    assert expected_speakers(session_of_two) == 2
    assert expected_speakers(note) == 1
    assert expected_speakers(written) is None

    sources.set_voices(session_of_two, 3)
    assert expected_speakers(session_of_two) == 3
    sources.set_voices(session_of_two, None)
    assert expected_speakers(session_of_two) == 2
    for wrong in (0, 4):
        with pytest.raises(ValueError):
            sources.set_voices(session_of_two, wrong)


def test_a_session_with_a_third_voice_is_heard_as_three_and_reaches_the_atlas(
    db: Session, user_id: uuid.UUID, providers: Providers, audio_bytes: bytes, tmp_path: Path
) -> None:
    transcriber = providers.transcriber
    assert isinstance(transcriber, FakeTranscriber)
    transcriber.script = THREE_VOICES
    source_id = upload(user_id, providers, audio_bytes, tmp_path, voices=3)
    run_pipeline(providers)

    assert transcriber.submissions[0]["num_speakers"] == 3
    speakers = {
        s.provider_label: s
        for s in db.scalars(select(Speaker).where(Speaker.source_id == source_id))
    }
    assert {label: s.role for label, s in speakers.items()} == {
        "speaker_0": "therapist",
        "speaker_1": "self",
        "speaker_2": "other",
    }
    # The third voice is nobody the atlas knows: it is tied to no person.
    assert speakers["speaker_2"].person_node_id is None
    spoken = db.scalars(
        select(Segment.text).where(Segment.speaker_id == speakers["speaker_2"].id)
    ).all()
    assert len(spoken) == 2 and spoken[0].startswith("I noticed that he goes quiet")
    source = db.get(Source, source_id)
    assert source is not None and source.status == "ready"


def test_what_only_a_third_voice_said_is_a_hypothesis() -> None:
    def said_by(role: SpeakerRole) -> rules.EvidenceFact:
        return rules.EvidenceFact(role, EvidenceBasis.EXPLICIT, EvidenceStance.SUPPORTS, WHEN)

    other = [said_by(SpeakerRole.OTHER)]
    assert rules.noticed_by(other) == []
    assert rules.status_from(rules.noticed_by(other)) is Status.HYPOTHESIS
    assert not rules.diagnosis_allowed(other)
    both = [said_by(SpeakerRole.OTHER), said_by(SpeakerRole.SELF)]
    assert rules.status_from(rules.noticed_by(both)) is Status.STATED


def test_the_owner_can_name_each_of_three_voices(
    signed_in: TestClient,
    account: tuple[uuid.UUID, str],
    providers: Providers,
    audio_bytes: bytes,
    tmp_path: Path,
) -> None:
    transcriber = providers.transcriber
    assert isinstance(transcriber, FakeTranscriber)
    transcriber.script = THREE_VOICES
    source_id = upload(account[0], providers, audio_bytes, tmp_path, voices=3)
    run_pipeline(providers)

    def listed() -> dict[str, str]:
        speakers = signed_in.get(f"{API}/sources/{source_id}/transcript").json()["speakers"]
        return {speaker["id"]: speaker["role"] for speaker in speakers}

    by_role = {role: speaker_id for speaker_id, role in listed().items()}
    first, second, third = by_role["therapist"], by_role["self"], by_role["other"]

    two_therapists = {first: "therapist", second: "self", third: "therapist"}
    refused = signed_in.put(f"{API}/sources/{source_id}/speakers", json={"roles": two_therapists})
    assert refused.status_code == 422
    # The owner says the model had the other two the wrong way round.
    swapped = {first: "other", second: "self", third: "therapist"}
    response = signed_in.put(f"{API}/sources/{source_id}/speakers", json={"roles": swapped})
    assert response.status_code == 200
    run_pipeline(providers)
    assert listed() == swapped
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "ready"


def test_the_api_takes_up_to_three_voices_and_only_for_a_recording(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    created = signed_in.post(f"{API}/sources", json={**SESSION, "voices": 3})
    assert created.status_code == 201
    with user_session(account[0]) as session:
        source = session.get(Source, uuid.UUID(created.json()["source"]["id"]))
        assert source is not None and expected_speakers(source) == 3
    assert signed_in.post(f"{API}/sources", json={**SESSION, "voices": 4}).status_code == 422
    assert signed_in.post(f"{API}/sources", json={**SESSION, "voices": 0}).status_code == 422
    written = {
        "kind": "journal",
        "title": "Invented entry",
        "occurred_at": "2026-03-02T18:00:00Z",
        "text": "Invented words.",
        "voices": 2,
    }
    assert signed_in.post(f"{API}/sources", json=written).status_code == 422


def test_imported_recordings_can_be_said_to_have_three_voices(
    providers: Providers, tmp_path: Path, audio_bytes: bytes
) -> None:
    (tmp_path / "2026-01-12 joint session.wav").write_bytes(audio_bytes)
    user_id = make_user()
    import_items(user_id, providers.blobs, audio_folder.read(tmp_path, voices=3), importer="audio")
    with user_session(user_id) as session:
        source = session.scalars(select(Source)).one()
        assert expected_speakers(source) == 3
    # Voices belong to recordings, and there is no fourth.
    assert main(["text", str(tmp_path), "--voices", "3"]) == 1
    with pytest.raises(SystemExit):
        main(["audio", str(tmp_path), "--voices", "4"])
