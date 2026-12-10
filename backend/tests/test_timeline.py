"""The timeline: what it gathers and from where (M23-T1). Invented data only."""

import datetime
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func

from atlas.db.models import Node, Source, TherapyAppointment
from atlas.db.session import user_session
from tests.support import Builder

API = "/api/v1"
UTC = datetime.UTC
DAILY = {"kind": "daily", "times": ["08:00"], "weekdays": []}
PERIOD = {"since": "2027-01-01T00:00:00Z", "until": "2027-04-01T00:00:00Z"}


def _timeline(client: TestClient, **params: Any) -> list[dict[str, Any]]:
    got = client.get(f"{API}/timeline", params={**PERIOD, **params})
    assert got.status_code == 200, got.json()["error"]["code"]
    entries: list[dict[str, Any]] = got.json()["entries"]
    return entries


def _regimen(client: TestClient, substance_id: str, **body: Any) -> Any:
    body.setdefault("dose_text", "one tablet")
    body.setdefault("schedule", DAILY)
    body.setdefault("started_on", "2027-02-01")
    made = client.post(f"{API}/regimens", json={"substance_id": substance_id, **body})
    assert made.status_code == 201, made.json()["error"]["code"]
    return made.json()


def _substance(client: TestClient, name: str = "Inventol") -> str:
    made = client.post(f"{API}/substances", json={"name": name})
    assert made.status_code == 201
    return str(made.json()["id"])


def _event(user_id: uuid.UUID, name: str, when: str | None, **attributes: str) -> uuid.UUID:
    """An invented session that names one event."""
    with user_session(user_id) as session:
        built = Builder(session, user_id).source(
            f"Session about {name}", datetime.datetime(2027, 1, 5, 10, tzinfo=UTC)
        )
        node = built.node("event", name)
        node.attributes = {**({"when": when} if when else {}), **attributes}
        session.flush()
        return node.id


def test_the_timeline_needs_sign_in(client: TestClient) -> None:
    assert client.get(f"{API}/timeline").status_code == 401


def test_an_empty_account_has_an_empty_line_and_a_default_period(signed_in: TestClient) -> None:
    got = signed_in.get(f"{API}/timeline").json()
    assert got["entries"] == []
    since = datetime.datetime.fromisoformat(got["since"])
    until = datetime.datetime.fromisoformat(got["until"])
    assert until - since == datetime.timedelta(days=180)


def test_sources_events_appointments_and_regimens_are_on_one_line_in_order(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    event_id = _event(account[0], "The move", "2027-02-10", precision="day", occurrence="happened")
    with user_session(account[0]) as session:
        session.add(
            TherapyAppointment(user_id=account[0], at=datetime.datetime(2027, 3, 3, 14, tzinfo=UTC))
        )
        session.add(
            Source(
                user_id=account[0],
                kind="check_in",
                title="A check-in note",
                occurred_at=datetime.datetime(2027, 2, 2, 9, tzinfo=UTC),
            )
        )
    _regimen(signed_in, _substance(signed_in), dose_text="one invented tablet")

    entries = _timeline(signed_in)
    assert [(entry["kind"], entry["title"]) for entry in entries] == [
        ("source", "Session about The move"),
        ("regimen_started", "Inventol"),
        ("event", "The move"),
        ("appointment", "Therapy appointment"),
    ]
    assert entries == sorted(entries, key=lambda entry: entry["at"])
    source, regimen, event, appointment = entries
    assert source["sub_kind"] == "therapy_session" and not source["date_only"]
    assert regimen["detail"] == "one invented tablet" and regimen["date_only"]
    assert regimen["at"].startswith("2027-02-01T12:00:00")
    assert event["ref_id"] == str(event_id) and event["date_only"] and not event["planned"]
    assert appointment["at"].startswith("2027-03-03T14:00:00")


def test_a_period_and_a_choice_of_kinds_narrow_the_line(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    _event(account[0], "The move", "2027-02-10")
    _regimen(signed_in, _substance(signed_in))
    assert [entry["kind"] for entry in _timeline(signed_in, kinds=["regimen_started"])] == [
        "regimen_started"
    ]
    later = _timeline(signed_in, since="2027-02-05T00:00:00Z")
    assert [entry["kind"] for entry in later] == ["event"]
    assert signed_in.get(f"{API}/timeline", params={"kinds": "anything"}).status_code == 422
    backwards = signed_in.get(
        f"{API}/timeline", params={"since": PERIOD["until"], "until": PERIOD["since"]}
    )
    assert backwards.status_code == 422 and backwards.json()["error"]["code"] == "period_empty"
    long = signed_in.get(
        f"{API}/timeline", params={"since": "2000-01-01T00:00:00Z", "until": PERIOD["until"]}
    )
    assert long.status_code == 422 and long.json()["error"]["code"] == "period_too_long"


def test_a_change_of_dose_is_one_entry_and_an_ending_is_another(signed_in: TestClient) -> None:
    substance = _substance(signed_in)
    first = _regimen(signed_in, substance, dose_text="one tablet", started_on="2027-01-10")
    _regimen(
        signed_in, substance, dose_text="two tablets", started_on="2027-02-01", replaces=first["id"]
    )
    other = _regimen(signed_in, _substance(signed_in, "Madeupamine"), started_on="2027-01-20")
    ended = signed_in.patch(f"{API}/regimens/{other['id']}", json={"ended_on": "2027-03-01"})
    assert ended.status_code == 200

    entries = _timeline(signed_in)
    assert [(entry["kind"], entry["title"], entry["at"][:10]) for entry in entries] == [
        ("regimen_started", "Inventol", "2027-01-10"),
        ("regimen_started", "Madeupamine", "2027-01-20"),
        ("regimen_changed", "Inventol", "2027-02-01"),
        ("regimen_ended", "Madeupamine", "2027-03-01"),
    ]
    assert entries[2]["detail"] == "one tablet → two tablets"


def test_an_event_is_placed_only_when_the_atlas_knows_its_date(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    _event(account[0], "The wedding", "2027-03-20", precision="month", occurrence="planned")
    _event(account[0], "Sometime", "2027-02-01", precision="unknown")
    _event(account[0], "No date", None)
    _event(account[0], "Not a date", "soon")
    entries = [entry for entry in _timeline(signed_in) if entry["kind"] == "event"]
    assert [entry["title"] for entry in entries] == ["The wedding"]
    assert entries[0]["planned"] and entries[0]["sub_kind"] == "month"
    assert not entries[0]["is_hypothesis"]


def test_a_deleted_event_is_not_on_the_line(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    event_id = _event(account[0], "The move", "2027-02-10")
    assert any(entry["kind"] == "event" for entry in _timeline(signed_in))
    with user_session(account[0]) as session:
        node = session.get(Node, event_id)
        assert node is not None
        node.deleted_at = func.now()
    assert not any(entry["kind"] == "event" for entry in _timeline(signed_in))


def test_one_owner_never_sees_anothers_line(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    _event(other_user_id, "Someone else's day", "2027-02-10")
    assert _timeline(signed_in) == []


def test_a_practice_session_is_on_the_line_by_the_practices_name(signed_in: TestClient) -> None:
    practice = signed_in.post(
        f"{API}/practices", json={"title": "Body scan", "url": "https://app.invalid/x"}
    ).json()
    started = signed_in.post(
        f"{API}/practice-sessions", json={"practice_id": practice["id"]}
    ).json()
    signed_in.patch(f"{API}/practice-sessions/{started['id']}", json={"end": True})
    entries = signed_in.get(f"{API}/timeline", params={"kinds": "practice_session"}).json()[
        "entries"
    ]
    assert [(entry["kind"], entry["title"]) for entry in entries] == [
        ("practice_session", "Body scan")
    ]
    assert entries[0]["ref_id"] == started["id"] and entries[0]["ends_at"] is not None
