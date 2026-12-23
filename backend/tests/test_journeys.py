"""Journeys (M25; plan v2 section 9.8). Invented data only."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import CompanionState, Job, Journey, JourneyEntry, MediaFile, Source
from atlas.db.session import user_session
from atlas.journeys import library
from atlas.providers.base import Providers
from tests.conftest import run_pipeline

API = "/api/v1"
SITTER = {"sitter_name": "Invented Sitter", "sitter_contact": "+354 555 0100"}


def make(client: TestClient, **body: Any) -> dict[str, Any]:
    made = client.post(f"{API}/journeys", json={"title": "An invented weekend", **body})
    assert made.status_code == 201, made.json()["error"]["code"]
    return dict(made.json())


def patch(client: TestClient, journey_id: str, **body: Any) -> Any:
    return client.patch(f"{API}/journeys/{journey_id}", json=body)


def moved(client: TestClient, journey_id: str, stage: str, **more: Any) -> dict[str, Any]:
    answer = patch(client, journey_id, stage=stage, **more)
    assert answer.status_code == 200, answer.json()["error"]["code"]
    assert answer.json()["stage"] == stage
    return dict(answer.json())


def code(answer: Any) -> tuple[int, str]:
    return answer.status_code, answer.json()["error"]["code"]


def in_session(client: TestClient) -> str:
    journey = make(client)["id"]
    assert patch(client, journey, **SITTER).status_code == 200
    moved(client, journey, "ready")
    moved(client, journey, "in_session")
    return str(journey)


def test_journeys_need_sign_in_and_the_csrf_token(
    client: TestClient, signed_in: TestClient
) -> None:
    del signed_in.headers["x-csrf-token"]
    assert signed_in.post(f"{API}/journeys", json={"title": "Invented"}).status_code == 403
    signed_in.cookies.clear()
    assert client.get(f"{API}/journeys").status_code == 401


def test_a_journey_starts_in_preparation_with_the_standing_item(signed_in: TestClient) -> None:
    made = make(signed_in, title="  An   invented weekend ")
    assert made["title"] == "An invented weekend" and made["stage"] == "preparing"
    assert made["checklist"] == [
        {"id": "clinicians", "text": library.STANDING_TEXT, "done": False, "standing": True}
    ]
    assert "therapist" in library.STANDING_TEXT and "prescriber" in library.STANDING_TEXT
    assert made["follow_up"] is False and made["started_at"] is None
    listed = signed_in.get(f"{API}/journeys").json()["journeys"]
    assert [row["id"] for row in listed] == [made["id"]]
    assert code(signed_in.post(f"{API}/journeys", json={"title": "  "})) == (422, "title_empty")


def test_what_the_owner_prepared_is_kept_and_the_standing_item_cannot_be_dropped(
    signed_in: TestClient,
) -> None:
    journey = make(signed_in)["id"]
    edited = patch(
        signed_in,
        journey,
        intention="  An invented intention. ",
        setting="An invented room.",
        grounding_notes="Feet on the floor.\nThis will pass.",
        playlist_url="https://music.invalid/list",
        checklist=[{"text": "Water by the bed"}, {"text": "   "}],
        **SITTER,
    ).json()
    assert edited["intention"] == "An invented intention."
    assert edited["playlist_url"] == "https://music.invalid/list"
    assert [item["text"] for item in edited["checklist"]] == [
        library.STANDING_TEXT, "Water by the bed",
    ]  # fmt: skip
    # Reworded or left out, the standing item is there as it was; it can be ticked.
    own = edited["checklist"][1]
    again = patch(
        signed_in,
        journey,
        checklist=[{"id": "clinicians", "text": "Never mind", "done": True}, {**own, "done": True}],
    ).json()
    assert again["checklist"][0] == {
        "id": "clinicians", "text": library.STANDING_TEXT, "done": True, "standing": True,
    }  # fmt: skip
    assert again["checklist"][1]["done"] is True and again["checklist"][1]["id"] == own["id"]
    kept = patch(signed_in, journey, checklist=[]).json()
    assert [item["id"] for item in kept["checklist"]] == ["clinicians"]
    assert kept["checklist"][0]["done"] is True
    assert code(patch(signed_in, journey, playlist_url="not a link")) == (422, "link_invalid")
    # A phone's keyboard writes "Https://": the link is kept, in lower case (review, R-13).
    typed = patch(signed_in, journey, playlist_url="Https://Music.Invalid/List")
    assert typed.json()["playlist_url"] == "https://music.invalid/List"
    assert patch(signed_in, journey, playlist_url="").json()["playlist_url"] is None


def test_a_journey_is_not_ready_with_no_sitter_unless_the_owner_says_so(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    journey = make(signed_in)["id"]
    assert code(patch(signed_in, journey, stage="ready")) == (409, "sitter_required")
    # A name with no way to reach them is not a sitter recorded.
    patch(signed_in, journey, sitter_name="Invented Sitter")
    assert code(patch(signed_in, journey, stage="ready")) == (409, "sitter_required")
    assert signed_in.get(f"{API}/journeys/{journey}").json()["stage"] == "preparing"

    ready = moved(signed_in, journey, "ready", without_sitter=True)
    assert ready["without_sitter"] is True
    with user_session(account[0]) as session:
        assert session.scalars(select(Journey.sitter_override_at)).one() is not None

    # Stepping back takes that word with it: it is asked for again the next time.
    moved(signed_in, journey, "preparing")
    with user_session(account[0]) as session:
        assert session.scalars(select(Journey.sitter_override_at)).one() is None
    assert code(patch(signed_in, journey, stage="ready")) == (409, "sitter_required")
    assert moved(signed_in, journey, "ready", without_sitter=True)["without_sitter"] is True

    # With a sitter recorded no override is needed, and none is shown.
    other = make(signed_in)["id"]
    patch(signed_in, other, **SITTER)
    assert moved(signed_in, other, "ready")["without_sitter"] is False
    # A journey that is ready cannot lose its sitter.
    assert code(patch(signed_in, other, sitter_contact="")) == (409, "sitter_required")
    # The override is only ever given with the step to ready.
    assert patch(signed_in, other, without_sitter=True).status_code == 422


def test_the_stages_go_one_way_with_two_steps_back(signed_in: TestClient) -> None:
    journey = make(signed_in)["id"]
    patch(signed_in, journey, **SITTER)
    for wrong in ("in_session", "integrating", "closed"):
        assert code(patch(signed_in, journey, stage=wrong)) == (409, "stage_not_next")
    moved(signed_in, journey, "ready")
    moved(signed_in, journey, "preparing")
    moved(signed_in, journey, "ready")
    started = moved(signed_in, journey, "in_session")
    assert started["started_at"] is not None and started["ended_at"] is None
    for wrong in ("preparing", "ready", "closed"):
        assert code(patch(signed_in, journey, stage=wrong)) == (409, "stage_not_next")
    ended = moved(signed_in, journey, "integrating")
    assert ended["ended_at"] >= ended["started_at"]
    moved(signed_in, journey, "closed")
    again = moved(signed_in, journey, "integrating")
    assert again["ended_at"] == ended["ended_at"]


def test_nothing_changes_and_nothing_is_written_while_in_session(signed_in: TestClient) -> None:
    journey = in_session(signed_in)
    assert code(patch(signed_in, journey, grounding_notes="Changed")) == (409, "in_session_fixed")
    assert code(patch(signed_in, journey, title="Changed")) == (409, "in_session_fixed")
    written = signed_in.post(
        f"{API}/journeys/{journey}/entries", json={"text": "An invented line."}
    )
    assert code(written) == (409, "in_session_fixed")
    assert code(signed_in.delete(f"{API}/journeys/{journey}")) == (409, "in_session_fixed")
    # One journey in session at a time.
    other = make(signed_in)["id"]
    patch(signed_in, other, **SITTER)
    moved(signed_in, other, "ready")
    assert code(patch(signed_in, other, stage="in_session")) == (409, "another_in_session")


def test_a_note_before_and_after_is_a_source_of_kind_note(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    journey = make(signed_in)["id"]
    before = signed_in.post(
        f"{API}/journeys/{journey}/entries", json={"text": "An invented line about hoping."}
    )
    assert before.status_code == 201 and before.json()["phase"] == "preparation"
    assert before.json()["source_kind"] == "note"
    patch(signed_in, journey, **SITTER)
    moved(signed_in, journey, "ready")
    moved(signed_in, journey, "in_session")
    moved(signed_in, journey, "integrating")
    after = signed_in.post(
        f"{API}/journeys/{journey}/entries", json={"text": "An invented line about the day after."}
    ).json()
    assert after["phase"] == "integration"
    read = signed_in.get(f"{API}/journeys/{journey}").json()
    assert [entry["phase"] for entry in read["entries"]] == ["preparation", "integration"]
    with user_session(account[0]) as session:
        kinds = session.scalars(select(Source.kind)).all()
        assert kinds == ["note", "note"]
        # Each says on itself that it came from a journey (a curated export reads this).
        marks = session.scalars(select(Source.metadata_)).all()
        assert all(library.is_marked(mark) for mark in marks)
    # The owner marks one to bring to therapy; the list says how many.
    flagged = signed_in.patch(
        f"{API}/journeys/{journey}/entries/{after['id']}", json={"for_therapy": True}
    )
    assert flagged.status_code == 200 and flagged.json()["for_therapy"] is True
    assert signed_in.get(f"{API}/journeys").json()["journeys"][0]["for_therapy"] == 1
    empty = signed_in.post(f"{API}/journeys/{journey}/entries", json={"text": "  "})
    assert code(empty) == (422, "note_empty")
    moved(signed_in, journey, "closed")
    closed = signed_in.post(f"{API}/journeys/{journey}/entries", json={"text": "Invented."})
    assert code(closed) == (409, "stage_fixed")
    # Removing the journey leaves what was written: each is a source of its own.
    assert signed_in.delete(f"{API}/journeys/{journey}").status_code == 204
    with user_session(account[0]) as session:
        assert len(session.scalars(select(Source.id)).all()) == 2
        assert session.scalars(select(JourneyEntry.id)).all() == []


def test_a_voice_note_recorded_in_session_is_not_processed_until_afterwards(
    signed_in: TestClient,
    account: tuple[uuid.UUID, str],
    providers: Providers,
    audio_bytes: bytes,
) -> None:
    journey = make(signed_in)["id"]
    early = signed_in.post(
        f"{API}/journeys/{journey}/voice-notes", json={"content_type": "audio/wav"}
    )
    assert code(early) == (409, "not_in_session")
    journey = in_session(signed_in)
    wrong = signed_in.post(
        f"{API}/journeys/{journey}/voice-notes", json={"content_type": "text/plain"}
    )
    assert wrong.status_code == 415
    target = signed_in.post(
        f"{API}/journeys/{journey}/voice-notes", json={"content_type": "audio/wav"}
    )
    assert target.status_code == 201 and target.json()["entry"]["phase"] == "session"
    lost = signed_in.post(
        f"{API}/journeys/{journey}/voice-notes", json={"content_type": "audio/wav"}
    ).json()
    source_id = target.json()["entry"]["source_id"]
    with user_session(account[0]) as session:
        key = session.scalars(
            select(MediaFile.storage_key).where(MediaFile.source_id == uuid.UUID(source_id))
        ).one()
    providers.blobs.put(key, audio_bytes, "audio/wav")

    # It cannot be confirmed by the ordinary route, and nothing is queued for it.
    held = signed_in.post(f"{API}/sources/{source_id}/complete")
    assert code(held) == (409, "journey_in_session")
    with user_session(account[0]) as session:
        assert session.scalars(select(Job.id)).all() == []
        assert session.get(Source, uuid.UUID(source_id)).status == "uploaded"  # type: ignore[union-attr]
    assert run_pipeline(providers) == 0

    after = moved(signed_in, journey, "integrating")
    # The one that arrived is queued; the one that never did is dropped.
    assert [entry["source_id"] for entry in after["entries"]] == [source_id]
    assert after["entries"][0]["source_status"] != "uploaded"
    with user_session(account[0]) as session:
        assert session.get(Source, uuid.UUID(lost["entry"]["source_id"])) is None
        queued = select(Job.id).where(Job.source_id == uuid.UUID(source_id))
        assert len(session.scalars(queued).all()) == 1
    assert run_pipeline(providers) > 0


def test_one_owner_never_sees_anothers_journeys(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    journey = make(signed_in)["id"]
    signed_in.post(f"{API}/journeys/{journey}/entries", json={"text": "An invented line."})
    with user_session(other_user_id) as session:
        assert library.listing(session) == []
        assert session.scalars(select(JourneyEntry.id)).all() == []


# --- No conversation while in session (plan v2 section 8.7) ---------------------


def _calls(providers: Providers) -> int:
    from atlas.providers.fakes import FakeExtractionModel, ScriptedConversationModel

    assert isinstance(providers.conversation, ScriptedConversationModel)
    assert isinstance(providers.extraction, FakeExtractionModel)
    return len(providers.conversation.requests) + len(providers.extraction.calls)


def test_while_a_journey_is_in_session_no_conversation_route_answers_and_no_model_is_called(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    from atlas.companion import journeys as door
    from atlas.db.models import Conversation, ConversationTurn, SafetyEvent

    # A conversation from before, so there is something to continue.
    conversation = signed_in.post(f"{API}/conversations", json={}).json()["id"]
    said = signed_in.post(
        f"{API}/conversations/{conversation}/turns", json={"text": "An invented line."}
    )
    assert said.status_code == 200
    journey = in_session(signed_in)
    before = _calls(providers)
    with user_session(account[0]) as session:
        turns = len(session.scalars(select(ConversationTurn.id)).all())
        events = len(session.scalars(select(SafetyEvent.id)).all())

    closed = [
        signed_in.post(f"{API}/conversations", json={}),
        signed_in.get(f"{API}/conversations"),
        signed_in.get(f"{API}/conversations/{conversation}"),
        signed_in.post(
            f"{API}/conversations/{conversation}/turns",
            json={"text": "An invented line that would need an answer."},
        ),
        signed_in.post(f"{API}/conversations/{conversation}/end"),
    ]
    for answer in closed:
        assert code(answer) == (409, door.CLOSED_CODE)
        assert answer.json()["error"]["message"] == door.CLOSED_TEXT
    # No greeting either: nothing asks the owner anything.
    assert signed_in.get(f"{API}/companion").json()["greeting"] is None

    # No model was called, nothing was checked, stored, ended or queued.
    assert _calls(providers) == before
    with user_session(account[0]) as session:
        assert len(session.scalars(select(ConversationTurn.id)).all()) == turns
        assert len(session.scalars(select(SafetyEvent.id)).all()) == events
        assert session.scalars(select(Conversation.ended_at)).all() == [None]

    # Afterwards the door is open again.
    moved(signed_in, journey, "integrating")
    again = signed_in.post(
        f"{API}/conversations/{conversation}/turns", json={"text": "An invented line."}
    )
    assert again.status_code == 200
    assert _calls(providers) > before


def test_home_carries_no_greeting_while_a_journey_is_in_session(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    """Ljós is away in session. Home must not show him speaking while every
    conversation route says the door is closed."""
    with user_session(account[0]) as session:
        session.add(CompanionState(user_id=account[0], onboarding_stage="met"))
    assert signed_in.get(f"{API}/home").json()["greeting"] is not None
    journey = in_session(signed_in)
    assert signed_in.get(f"{API}/home").json()["greeting"] is None
    assert signed_in.get(f"{API}/companion").json()["greeting"] is None
    moved(signed_in, journey, "integrating")
    assert signed_in.get(f"{API}/home").json()["greeting"] is not None


def test_the_companion_role_reads_whether_a_journey_is_in_session_and_none_of_its_words(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from atlas.companion import journeys as door
    from atlas.companion.session import companion_session

    in_session(signed_in)
    with companion_session(account[0]) as session:
        assert door.in_session(session)
        for privilege in ("INSERT", "UPDATE", "DELETE"):
            assert not session.scalar(
                text("SELECT has_table_privilege(current_user, 'journeys', :p)"), {"p": privilege}
            )
        assert not session.scalar(
            text("SELECT has_table_privilege(current_user, 'journey_entries', 'SELECT')")
        )
    for column in ("title", "intention", "setting", "sitter_name", "grounding_notes"):
        try:
            with companion_session(account[0]) as session:
                session.execute(text(f"SELECT {column} FROM journeys"))
        except DBAPIError:
            continue
        raise AssertionError(f"the companion role read {column}")


# --- The days after (M25-T4) ---------------------------------------------------


def _after_block(providers: Providers) -> str | None:
    from tests.test_memory import replies

    for part in replies(providers)[-1].system:
        if part.text.startswith("The days after."):
            return part.text
    return None


def test_ljos_is_told_of_the_days_after_only_when_the_owner_asked_and_nothing_of_the_journey(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    import datetime

    from sqlalchemy import update

    from atlas.companion import journeys as after
    from tests.test_memory import say, start

    journey = make(signed_in, title="An invented weekend by the sea")["id"]
    patch(signed_in, journey, intention="An invented intention about grief.", **SITTER)
    moved(signed_in, journey, "ready")
    moved(signed_in, journey, "in_session")
    moved(signed_in, journey, "integrating")

    # Not asked for: he is told nothing.
    say(signed_in, start(signed_in), "An invented line about the week.")
    assert _after_block(providers) is None

    assert patch(signed_in, journey, follow_up=True).json()["follow_up"] is True
    say(signed_in, start(signed_in), "An invented line about the week.")
    block = _after_block(providers)
    assert block is not None and "ended today" in block
    # That it happened and when; none of the owner's words about it.
    everything = "\n".join(part.text for part in _last(providers).system)
    for theirs in ("by the sea", "grief", "Invented Sitter", "555"):
        assert theirs not in everything
    with user_session(account[0]) as session:
        from atlas.db.models import ConversationTurn

        versions = session.scalars(
            select(ConversationTurn.prompt_version).where(ConversationTurn.model.is_not(None))
        ).all()
        assert any(after.VERSION in (version or "") for version in versions)

        # After two weeks he is no longer told.
        long_ago = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=15)
        session.execute(
            update(Journey).values(
                started_at=long_ago - datetime.timedelta(hours=6), ended_at=long_ago
            )
        )
    say(signed_in, start(signed_in), "An invented line about the week.")
    assert _after_block(providers) is None


def _last(providers: Providers) -> Any:
    from tests.test_memory import replies

    return replies(providers)[-1]


def test_a_closed_journey_is_not_followed_up(signed_in: TestClient, providers: Providers) -> None:
    from tests.test_memory import say, start

    journey = in_session(signed_in)
    moved(signed_in, journey, "integrating")
    patch(signed_in, journey, follow_up=True)
    moved(signed_in, journey, "closed")
    say(signed_in, start(signed_in), "An invented line about the week.")
    assert _after_block(providers) is None


def test_in_the_days_after_advice_on_the_trip_is_not_said(
    signed_in: TestClient, providers: Providers
) -> None:
    """A trip is a holiday until a journey the owner asked him to follow has ended.
    Then it is that session: advice on it is refused, and the fixed line is said."""
    from atlas.companion import reply
    from tests.test_memory import model_of, say, start

    advice = "You could plan the trip for the summer."
    model_of(providers).script = [advice]
    before = say(signed_in, start(signed_in), "An invented line about the summer.")
    assert before[-1]["turn"]["text"] == advice

    journey = in_session(signed_in)
    moved(signed_in, journey, "integrating")
    patch(signed_in, journey, follow_up=True)
    model_of(providers).script = [advice, advice]
    after = say(signed_in, start(signed_in), "An invented line about the summer.")
    assert after[-1]["turn"]["text"] == reply.SAFE_DOSING_TEXT


def test_how_long_ago_is_said_in_days() -> None:
    import datetime

    from atlas.companion import journeys as after

    now = datetime.datetime(2027, 3, 10, 9, 0, tzinfo=datetime.UTC)
    assert after.when(now - datetime.timedelta(hours=2), now) == "today"
    assert after.when(now - datetime.timedelta(hours=20), now) == "yesterday"
    assert after.when(now - datetime.timedelta(days=5), now) == "5 days ago"


def test_a_journey_is_on_the_timeline_by_its_name(signed_in: TestClient) -> None:
    import datetime

    ahead = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=30)
    planned = make(signed_in, title="Planned and invented", planned_for=ahead.isoformat())
    held = in_session(signed_in)
    moved(signed_in, held, "integrating")
    make(signed_in, title="No date yet")
    entries = signed_in.get(f"{API}/timeline", params={"kinds": "journey"}).json()["entries"]
    assert [(e["title"], e["planned"]) for e in entries] == [
        ("An invented weekend", False),
        ("Planned and invented", True),
    ]
    assert entries[1]["ref_id"] == planned["id"]
