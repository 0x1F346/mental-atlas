"""The therapy hub: appointments and homework (M20-T1). Invented data only."""

import datetime
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import HomeworkItem, Source, TherapyAppointment
from atlas.db.session import user_session

API = "/api/v1"
NOW = datetime.datetime.now(datetime.UTC)


def _source(user_id: uuid.UUID, kind: str = "therapy_session", title: str = "Session") -> uuid.UUID:
    with user_session(user_id) as session:
        source = Source(user_id=user_id, kind=kind, title=title, occurred_at=NOW)
        session.add(source)
        session.flush()
        return source.id


def _appointment(client: TestClient, **body: object) -> dict[str, object]:
    body.setdefault("at", (NOW + datetime.timedelta(days=2)).isoformat())
    created = client.post(f"{API}/therapy/appointments", json=body)
    assert created.status_code == 201, created.json()["error"]["code"]
    stored: dict[str, object] = created.json()
    return stored


def _homework(client: TestClient, text: str = "Write down one thing each evening", **body: object):  # type: ignore[no-untyped-def]
    created = client.post(f"{API}/homework", json={"text": text, **body})
    assert created.status_code == 201, created.json()["error"]["code"]
    return created.json()


# --- Sign-in ------------------------------------------------------------------


def test_the_hub_needs_sign_in_and_the_csrf_token(
    client: TestClient, signed_in: TestClient
) -> None:
    del signed_in.headers["x-csrf-token"]
    when = {"at": NOW.isoformat()}
    assert signed_in.post(f"{API}/therapy/appointments", json=when).status_code == 403
    assert signed_in.post(f"{API}/homework", json={"text": "Invented"}).status_code == 403
    signed_in.cookies.clear()
    assert client.get(f"{API}/therapy/appointments").status_code == 401
    assert client.get(f"{API}/homework").status_code == 401


# --- Appointments -------------------------------------------------------------


def test_an_appointment_is_stored_as_given_and_listed_latest_first(
    signed_in: TestClient,
) -> None:
    later = _appointment(
        signed_in, at="2027-02-11T14:00:00+01:00", notes_for_session="  Ask about the review.  "
    )
    earlier = _appointment(signed_in, at="2027-02-04T14:00:00+01:00")
    assert later["notes_for_session"] == "Ask about the review."
    assert later["source_id"] is None and later["source_title"] is None
    assert datetime.datetime.fromisoformat(str(later["at"])) == datetime.datetime(
        2027, 2, 11, 13, tzinfo=datetime.UTC
    )
    listed = signed_in.get(f"{API}/therapy/appointments").json()["appointments"]
    assert [row["id"] for row in listed] == [later["id"], earlier["id"]]


def test_a_time_without_a_zone_is_refused(signed_in: TestClient) -> None:
    refused = signed_in.post(f"{API}/therapy/appointments", json={"at": "2027-02-11T14:00:00"})
    assert refused.status_code == 422


def test_an_appointment_can_be_moved_given_notes_and_removed(signed_in: TestClient) -> None:
    row = _appointment(signed_in)
    path = f"{API}/therapy/appointments/{row['id']}"
    moved = signed_in.patch(path, json={"at": "2027-03-01T09:30:00+00:00"}).json()
    assert moved["at"].startswith("2027-03-01T09:30:00")
    noted = signed_in.patch(path, json={"notes_for_session": "An invented note."}).json()
    assert noted["notes_for_session"] == "An invented note."
    assert noted["at"] == moved["at"]
    assert signed_in.patch(path, json={}).status_code == 422
    assert signed_in.delete(path).status_code == 204
    assert signed_in.get(f"{API}/therapy/appointments").json()["appointments"] == []
    assert signed_in.delete(path).status_code == 404
    assert signed_in.patch(path, json={"notes_for_session": "x"}).status_code == 404


def test_only_a_therapy_session_goes_with_an_appointment_and_only_with_one(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    session_id = _source(account[0], title="An invented session")
    journal_id = _source(account[0], kind="journal")
    first, second = _appointment(signed_in), _appointment(signed_in)
    path = f"{API}/therapy/appointments"

    refused = signed_in.patch(f"{path}/{first['id']}", json={"source_id": str(journal_id)})
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "not_a_session")
    missing = signed_in.patch(f"{path}/{first['id']}", json={"source_id": str(uuid.uuid4())})
    assert missing.status_code == 404

    tied = signed_in.patch(f"{path}/{first['id']}", json={"source_id": str(session_id)}).json()
    assert tied["source_id"] == str(session_id)
    assert tied["source_title"] == "An invented session"
    # Saying it again changes nothing; another appointment cannot have it.
    assert signed_in.patch(f"{path}/{first['id']}", json={"source_id": str(session_id)}).is_success
    taken = signed_in.patch(f"{path}/{second['id']}", json={"source_id": str(session_id)})
    assert (taken.status_code, taken.json()["error"]["code"]) == (409, "session_taken")

    # Leaving the session out keeps it; null takes it off.
    kept = signed_in.patch(f"{path}/{first['id']}", json={"notes_for_session": ""}).json()
    assert kept["source_id"] == str(session_id)
    freed = signed_in.patch(f"{path}/{first['id']}", json={"source_id": None}).json()
    assert freed["source_id"] is None


def test_an_appointment_outlives_its_recording(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    session_id = _source(account[0])
    row = _appointment(signed_in, source_id=str(session_id))
    assert row["source_id"] == str(session_id)
    assert signed_in.delete(f"{API}/sources/{session_id}").status_code == 204
    listed = signed_in.get(f"{API}/therapy/appointments").json()["appointments"]
    assert [(item["id"], item["source_id"]) for item in listed] == [(row["id"], None)]


# --- Homework -----------------------------------------------------------------


def test_homework_the_owner_writes_is_open_at_once(signed_in: TestClient) -> None:
    stored = _homework(signed_in, "  Write down   one thing each evening ", due_on="2027-02-10")
    assert stored == {
        "id": stored["id"],
        "text": "Write down one thing each evening",
        "state": "open",
        "origin": "owner",
        "due_on": "2027-02-10",
        "done_at": None,
        "from_source_id": None,
        "from_source_title": None,
        "from_segment_id": None,
        "from_quote": None,
    }
    assert signed_in.get(f"{API}/homework").json()["homework"] == [stored]


def test_homework_needs_words_and_not_too_many(signed_in: TestClient) -> None:
    blank = signed_in.post(f"{API}/homework", json={"text": "   "})
    assert (blank.status_code, blank.json()["error"]["code"]) == (422, "text_missing")
    long = signed_in.post(f"{API}/homework", json={"text": "word " * 200})
    assert (long.status_code, long.json()["error"]["code"]) == (422, "text_too_long")


def test_homework_moves_between_states_and_never_back_to_proposed(
    signed_in: TestClient,
) -> None:
    item = _homework(signed_in)
    path = f"{API}/homework/{item['id']}"
    done = signed_in.patch(path, json={"state": "done"}).json()
    assert done["state"] == "done" and done["done_at"] is not None
    again = signed_in.patch(path, json={"state": "open"}).json()
    assert again["state"] == "open" and again["done_at"] is None
    assert signed_in.patch(path, json={"state": "dropped"}).json()["state"] == "dropped"
    assert signed_in.patch(path, json={"state": "proposed"}).status_code == 422
    assert signed_in.patch(path, json={}).status_code == 422


def test_homework_text_and_date_can_be_changed_and_the_date_taken_off(
    signed_in: TestClient,
) -> None:
    item = _homework(signed_in, due_on="2027-02-10")
    path = f"{API}/homework/{item['id']}"
    changed = signed_in.patch(path, json={"text": "Call Ruth on Sunday"}).json()
    assert (changed["text"], changed["due_on"]) == ("Call Ruth on Sunday", "2027-02-10")
    assert signed_in.patch(path, json={"due_on": "2027-02-12"}).json()["due_on"] == "2027-02-12"
    assert signed_in.patch(path, json={"due_on": None}).json()["due_on"] is None
    assert signed_in.delete(path).status_code == 204
    assert signed_in.delete(path).status_code == 404


def test_the_list_puts_what_waits_first_then_open_by_date_then_the_rest(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    undated = _homework(signed_in, "No date")
    late = _homework(signed_in, "Later", due_on="2027-03-01")
    soon = _homework(signed_in, "Sooner", due_on="2027-02-01")
    finished = _homework(signed_in, "Finished")
    signed_in.patch(f"{API}/homework/{finished['id']}", json={"state": "done"})
    with user_session(account[0]) as session:
        proposed = HomeworkItem(
            user_id=account[0], text="Proposed", state="proposed", origin="therapist"
        )
        session.add(proposed)
        session.flush()
        proposed_id = str(proposed.id)
    listed = signed_in.get(f"{API}/homework").json()["homework"]
    assert [row["id"] for row in listed] == [
        proposed_id, soon["id"], late["id"], undated["id"], finished["id"],
    ]  # fmt: skip
    only_open = signed_in.get(f"{API}/homework", params={"state": "open"}).json()["homework"]
    assert [row["text"] for row in only_open] == ["Sooner", "Later", "No date"]
    # A proposal becomes the owner's when they accept it.
    accepted = signed_in.patch(f"{API}/homework/{proposed_id}", json={"state": "open"}).json()
    assert (accepted["state"], accepted["origin"]) == ("open", "therapist")


# --- Another user ---------------------------------------------------------------


def test_another_user_sees_and_changes_none_of_it(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    appointment = _appointment(signed_in)
    item = _homework(signed_in)
    with user_session(other_user_id) as session:
        assert session.scalars(select(TherapyAppointment)).all() == []
        assert session.scalars(select(HomeworkItem)).all() == []
        assert session.get(TherapyAppointment, uuid.UUID(str(appointment["id"]))) is None
        assert session.get(HomeworkItem, uuid.UUID(item["id"])) is None


# --- Home ---------------------------------------------------------------------


def _due(client: TestClient, **params: str) -> list[dict[str, object]]:
    cards = client.get(f"{API}/home", params=params).json()["cards"]
    return [card for card in cards if card["kind"] == "due"]


def test_home_shows_an_appointment_within_a_week_and_no_other(signed_in: TestClient) -> None:
    assert _due(signed_in) == []
    _appointment(signed_in, at=(NOW + datetime.timedelta(days=9)).isoformat())
    _appointment(signed_in, at=(NOW - datetime.timedelta(days=1)).isoformat())
    assert _due(signed_in) == []
    soon = _appointment(signed_in, at=(NOW + datetime.timedelta(days=3)).isoformat())
    cards = _due(signed_in)
    assert [(card["title"], card["href"], card["detail"]) for card in cards] == [
        ("Therapy", "/therapy", None)
    ]
    assert cards[0]["at"] == soon["at"]


def test_home_shows_homework_due_in_the_next_three_days_and_never_what_is_late(
    signed_in: TestClient,
) -> None:
    today = datetime.date(2027, 2, 10)
    asked = {"today": today.isoformat()}
    _homework(signed_in, "Late", due_on="2027-02-09")
    _homework(signed_in, "Far off", due_on="2027-02-14")
    _homework(signed_in, "No date")
    assert _due(signed_in, **asked) == []
    near = _homework(signed_in, "Near", due_on="2027-02-12")
    _homework(signed_in, "Nearer but done", due_on="2027-02-11")
    listed = signed_in.get(f"{API}/homework").json()["homework"]
    done = next(row for row in listed if row["text"] == "Nearer but done")
    signed_in.patch(f"{API}/homework/{done['id']}", json={"state": "done"})
    cards = _due(signed_in, **asked)
    assert [(card["title"], card["detail"]) for card in cards] == [("For therapy", near["text"])]
    # No card says that anything is late or counts what was missed (rule 17).
    words = " ".join(f"{card['title']} {card['detail']}" for card in cards).lower()
    assert not any(word in words for word in ("late", "overdue", "missed", "still"))
