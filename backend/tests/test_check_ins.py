"""Check-ins: the numbers are a signal, the note is a source. Invented data only."""

import datetime
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError

from atlas.companion.session import companion_session
from atlas.db.models import CheckIn, Node, Source, Statement
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import SourceKind
from atlas.providers.base import Providers
from atlas.providers.fakes import ScriptedConversationModel
from atlas.review.modes import ReviewMode, set_review_modes
from tests.conftest import run_pipeline
from tests.test_ingestion import JOURNAL

API = "/api/v1"
PLAIN = {"mood": 3, "energy": 4}


def test_check_ins_require_sign_in_and_the_csrf_token(
    client: TestClient, signed_in: TestClient
) -> None:
    del signed_in.headers["x-csrf-token"]
    assert signed_in.post(f"{API}/check-ins", json=PLAIN).status_code == 403
    signed_in.cookies.clear()
    assert client.get(f"{API}/check-ins").status_code == 401


def test_a_check_in_is_stored_as_given_and_read_back(signed_in: TestClient) -> None:
    body = {
        "at": "2026-03-02T07:30:00+00:00",
        "mood": 2,
        "energy": 3,
        "sleep_hours": 6.5,
        "sleep_quality": 4,
        "tags": ["  work ", "slept late", "work", ""],
    }
    created = signed_in.post(f"{API}/check-ins", json=body)
    assert created.status_code == 201, created.json()
    stored = created.json()
    assert stored["tags"] == ["work", "slept late"]
    assert stored["note_source_id"] is None
    assert {key: stored[key] for key in ("mood", "energy", "sleep_hours", "sleep_quality")} == {
        "mood": 2,
        "energy": 3,
        "sleep_hours": 6.5,
        "sleep_quality": 4,
    }
    assert datetime.datetime.fromisoformat(stored["at"]) == datetime.datetime(
        2026, 3, 2, 7, 30, tzinfo=datetime.UTC
    )
    listed = signed_in.get(f"{API}/check-ins").json()
    assert listed["check_ins"] == [stored]
    assert listed["tags"] == ["work", "slept late"]
    # Without a note nothing is a source and nothing is queued.
    assert signed_in.get(f"{API}/sources").json() == []


def test_only_mood_and_energy_are_needed_and_the_time_is_now(signed_in: TestClient) -> None:
    stored = signed_in.post(f"{API}/check-ins", json=PLAIN).json()
    assert stored["sleep_hours"] is None and stored["sleep_quality"] is None
    at = datetime.datetime.fromisoformat(stored["at"])
    assert abs(datetime.datetime.now(datetime.UTC) - at) < datetime.timedelta(minutes=1)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"mood": 0}, "invalid_request"),
        ({"energy": 6}, "invalid_request"),
        ({"sleep_hours": 25}, "invalid_request"),
        ({"sleep_quality": 9}, "invalid_request"),
        ({"mood": None}, "invalid_request"),
        ({"at": "2999-01-01T00:00:00Z"}, "time_in_future"),
        ({"at": "2026-03-02T07:30:00"}, "time_needs_zone"),
        ({"tags": [f"tag {i}" for i in range(9)]}, "too_many_tags"),
        ({"tags": ["a private word " + "x" * 40]}, "tag_too_long"),
        ({"note": "a private note " + "x" * 4000}, "note_too_long"),
    ],
)
def test_a_check_in_out_of_range_is_refused_without_echoing_it(
    signed_in: TestClient, change: dict[str, object], code: str
) -> None:
    response = signed_in.post(f"{API}/check-ins", json={**PLAIN, **change})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code
    assert "private" not in response.text
    assert signed_in.get(f"{API}/check-ins").json()["check_ins"] == []
    assert signed_in.get(f"{API}/sources").json() == []


def test_the_database_holds_the_ranges_too(user_id: uuid.UUID) -> None:
    for bad in ({"mood": 6, "energy": 3}, {"mood": 3, "energy": 0}):
        with pytest.raises(DBAPIError), user_session(user_id) as session:
            session.add(CheckIn(user_id=user_id, **bad))
            session.flush()


def test_check_ins_are_listed_newest_first_within_a_period(signed_in: TestClient) -> None:
    for day in (1, 3, 2):
        signed_in.post(f"{API}/check-ins", json={**PLAIN, "at": f"2026-03-0{day}T08:00:00Z"})

    def days(**params: object) -> list[str]:
        found = signed_in.get(f"{API}/check-ins", params=params)  # type: ignore[arg-type]
        return [row["at"][8:10] for row in found.json()["check_ins"]]

    assert days() == ["03", "02", "01"]
    assert days(since="2026-03-02T00:00:00Z", until="2026-03-03T00:00:00Z") == ["02"]
    assert days(limit=1) == ["03"]


def test_a_note_becomes_a_check_in_source_and_reaches_the_atlas(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    at = "2026-03-02T07:30:00+00:00"
    stored = signed_in.post(f"{API}/check-ins", json={**PLAIN, "at": at, "note": JOURNAL}).json()
    source_id = stored["note_source_id"]
    assert source_id is not None
    run_pipeline(providers)

    source = signed_in.get(f"{API}/sources/{source_id}").json()
    assert source["kind"] == "check_in" and source["status"] == "ready"
    assert datetime.datetime.fromisoformat(source["occurred_at"]) == (
        datetime.datetime.fromisoformat(at)
    )
    transcript = signed_in.get(f"{API}/sources/{source_id}/transcript").json()
    assert [speaker["role"] for speaker in transcript["speakers"]] == ["self"]
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(Statement))
        assert session.scalar(select(func.count()).select_from(Node).where(~Node.is_system))
    assert signed_in.get(f"{API}/check-ins").json()["check_ins"][0]["note_source_id"] == source_id


def test_with_review_on_a_note_waits_for_the_owner(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    with user_session(account[0]) as session:
        set_review_modes(session, account[0], {SourceKind.CHECK_IN: ReviewMode.ALWAYS})
    stored = signed_in.post(f"{API}/check-ins", json={**PLAIN, "note": JOURNAL}).json()
    run_pipeline(providers)
    source = signed_in.get(f"{API}/sources/{stored['note_source_id']}").json()
    assert source["status"] == "needs_review"
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(Statement)) == 0
        assert session.scalar(select(func.count()).select_from(Node).where(~Node.is_system)) == 0


def test_the_same_words_on_two_check_ins_are_two_notes(signed_in: TestClient) -> None:
    first = signed_in.post(f"{API}/check-ins", json={**PLAIN, "note": "Tired today."})
    second = signed_in.post(f"{API}/check-ins", json={**PLAIN, "note": "Tired today."})
    assert first.status_code == second.status_code == 201
    assert first.json()["note_source_id"] != second.json()["note_source_id"]
    # A journal entry is still refused when the same text is pasted twice.
    entry = {"kind": "journal", "title": "Invented", "occurred_at": "2026-03-02T18:00:00Z"}
    assert signed_in.post(f"{API}/sources", json={**entry, "text": "Twice."}).status_code == 201
    assert signed_in.post(f"{API}/sources", json={**entry, "text": "Twice."}).status_code == 409


def test_a_blank_note_is_no_note(signed_in: TestClient) -> None:
    stored = signed_in.post(f"{API}/check-ins", json={**PLAIN, "note": "   \n "}).json()
    assert stored["note_source_id"] is None
    assert signed_in.get(f"{API}/sources").json() == []


def test_deleting_the_note_keeps_the_numbers(signed_in: TestClient, providers: Providers) -> None:
    stored = signed_in.post(f"{API}/check-ins", json={**PLAIN, "note": JOURNAL}).json()
    run_pipeline(providers)
    assert signed_in.delete(f"{API}/sources/{stored['note_source_id']}").status_code in (200, 204)
    kept = signed_in.get(f"{API}/check-ins").json()["check_ins"]
    assert len(kept) == 1 and kept[0]["mood"] == 3 and kept[0]["note_source_id"] is None


def test_a_check_in_note_cannot_be_uploaded_as_a_source(signed_in: TestClient) -> None:
    entry = {"kind": "check_in", "title": "Invented", "occurred_at": "2026-03-02T18:00:00Z"}
    response = signed_in.post(f"{API}/sources", json={**entry, "text": "Hello."})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "kind_not_uploadable"


def test_one_users_check_ins_are_invisible_to_another(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    with user_session(other_user_id) as session:
        session.add(CheckIn(user_id=other_user_id, mood=1, energy=1, tags=["theirs"]))
    listed = signed_in.get(f"{API}/check-ins").json()
    assert listed == {"check_ins": [], "tags": []}


def test_no_provider_but_the_blob_store_is_asked_for_a_check_in(
    signed_in: TestClient, providers: Providers
) -> None:
    """Signals are entered, never inferred: no model sees a check-in being made."""
    signed_in.post(f"{API}/check-ins", json={**PLAIN, "tags": ["calm"], "note": "A few words."})
    signed_in.get(f"{API}/check-ins")
    assert isinstance(providers.conversation, ScriptedConversationModel)
    assert providers.conversation.requests == []


def test_the_companion_reads_check_ins_and_cannot_write_them(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        session.add(CheckIn(user_id=user_id, mood=2, energy=2))
    with companion_session(user_id) as session:
        assert session.scalar(select(CheckIn.mood)) == 2
    for change in ("insert", "update", "delete"):
        with pytest.raises(DBAPIError), companion_session(user_id) as session:
            if change == "insert":
                session.add(CheckIn(user_id=user_id, mood=5, energy=5))
            elif change == "update":
                row = session.scalars(select(CheckIn)).one()
                row.mood = 5
            else:
                session.delete(session.scalars(select(CheckIn)).one())
            session.flush()
    with user_session(user_id) as session:
        assert session.scalars(select(CheckIn.mood)).all() == [2]
        assert session.scalar(select(func.count()).select_from(Source)) == 0
