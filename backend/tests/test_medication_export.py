"""The history for a prescriber (M21-T4). Invented data only."""

import datetime
import uuid
from typing import Any

from fastapi.testclient import TestClient

from atlas.db.models import CheckIn
from atlas.db.session import user_session

API = "/api/v1"
PERIOD: dict[str, Any] = {
    "period_from": "2027-03-01",
    "period_to": "2027-03-07",
    "utc_offset_minutes": 60,
}


def _regimen(client: TestClient, name: str, **body: object) -> str:
    substance = client.post(f"{API}/substances", json={"name": name}).json()
    body.setdefault("dose_text", "one tablet")
    body.setdefault("schedule", {"kind": "daily", "times": ["08:00", "21:00"]})
    body.setdefault("started_on", "2027-02-01")
    created = client.post(f"{API}/regimens", json={"substance_id": substance["id"], **body})
    assert created.status_code == 201
    return str(created.json()["id"])


def _log(client: TestClient, regimen_id: str, outcome: str, due_at: str | None, at: str) -> None:
    body = {"regimen_id": regimen_id, "outcome": outcome, "at": at}
    if due_at is not None:
        body["due_at"] = due_at
    assert client.post(f"{API}/intake", json=body).status_code == 201


def _export(client: TestClient, **params: Any) -> Any:
    got = client.get(f"{API}/medication/export", params={**PERIOD, **params})
    assert got.status_code == 200
    return got.json()


def test_the_history_counts_what_was_logged_and_what_the_schedule_asked_for(
    signed_in: TestClient,
) -> None:
    regimen = _regimen(signed_in, "Inventol", reason_text="For sleep.", prescriber="Dr Example")
    _log(signed_in, regimen, "taken", "2027-03-01T08:00:00+01:00", "2027-03-01T08:05:00+01:00")
    _log(signed_in, regimen, "late", "2027-03-01T21:00:00+01:00", "2027-03-01T23:30:00+01:00")
    _log(signed_in, regimen, "skipped", "2027-03-02T08:00:00+01:00", "2027-03-02T09:00:00+01:00")
    # Outside the period on the owner's clock, though inside it in UTC terms or not.
    _log(signed_in, regimen, "taken", "2027-02-28T21:00:00+01:00", "2027-02-28T21:00:00+01:00")
    _log(signed_in, regimen, "taken", "2027-03-08T08:00:00+01:00", "2027-03-08T08:00:00+01:00")
    (row,) = _export(signed_in)["regimens"]
    assert row["substance_name"] == "Inventol" and row["dose_text"] == "one tablet"
    assert (row["reason_text"], row["prescriber"]) == ("For sleep.", "Dr Example")
    assert (row["scheduled"], row["taken"], row["late"], row["skipped"]) == (14, 1, 1, 1)
    assert row["nothing_logged"] == 11


def test_the_history_holds_no_rate_and_no_judgement(signed_in: TestClient) -> None:
    _regimen(signed_in, "Inventol")
    document = _export(signed_in)
    assert set(document) == {"period_from", "period_to", "regimens", "check_ins"}
    assert set(document["regimens"][0]) == {
        "substance_name", "substance_kind", "form", "dose_text", "schedule", "started_on",
        "ended_on", "reason_text", "prescriber", "scheduled", "taken", "skipped", "late",
        "nothing_logged",
    }  # fmt: skip


def test_a_regimen_counts_only_its_own_days_and_one_outside_the_period_is_left_out(
    signed_in: TestClient,
) -> None:
    _regimen(signed_in, "Aldomir", started_on="2027-03-06")
    _regimen(signed_in, "Brevon", started_on="2027-02-01", ended_on="2027-03-02")
    _regimen(signed_in, "Cendil", started_on="2027-01-01", ended_on="2027-02-20")
    _regimen(signed_in, "Dormix", started_on="2027-03-08")
    weekly = {"kind": "weekly", "times": ["09:00"], "weekdays": [0, 3]}
    _regimen(signed_in, "Ethoval", schedule=weekly)
    needed = _regimen(signed_in, "Fenorin", schedule={"kind": "as_needed"})
    _log(signed_in, needed, "taken", None, "2027-03-03T15:00:00+01:00")
    _log(signed_in, needed, "taken", None, "2027-03-04T15:00:00+01:00")
    rows = {row["substance_name"]: row for row in _export(signed_in)["regimens"]}
    assert list(rows) == ["Aldomir", "Brevon", "Ethoval", "Fenorin"]
    assert rows["Aldomir"]["scheduled"] == 4 and rows["Brevon"]["scheduled"] == 4
    # Monday 1 March and Thursday 4 March.
    assert rows["Ethoval"]["scheduled"] == 2
    assert (rows["Fenorin"]["scheduled"], rows["Fenorin"]["taken"]) == (0, 2)
    assert rows["Fenorin"]["nothing_logged"] == 0


def test_the_history_carries_the_numbers_of_check_ins_and_never_a_note(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    user_id = account[0]
    with user_session(user_id) as session:
        for day, mood in ((1, 2), (5, 4), (9, 5)):
            session.add(
                CheckIn(
                    user_id=user_id,
                    at=datetime.datetime(2027, 3, day, 12, tzinfo=datetime.UTC),
                    mood=mood,
                    energy=3,
                    sleep_hours=6.5,
                    tags=["an invented tag"],
                )
            )
    found = _export(signed_in)["check_ins"]
    assert [(row["mood"], row["energy"], row["sleep_hours"]) for row in found] == [
        (2, 3, 6.5),
        (4, 3, 6.5),
    ]
    assert set(found[0]) == {"at", "mood", "energy", "sleep_hours", "sleep_quality"}


def test_a_period_must_run_forward_and_be_a_year_or_less(
    client: TestClient, signed_in: TestClient
) -> None:
    def status(**params: Any) -> tuple[int, str]:
        got = signed_in.get(f"{API}/medication/export", params={**PERIOD, **params})
        return got.status_code, got.json().get("error", {}).get("code", "")

    assert status(period_to="2027-02-01") == (422, "dates_out_of_order")
    assert status(period_to="2028-03-01") == (422, "period_too_long")
    assert status(utc_offset_minutes=900)[0] == 422
    assert signed_in.get(f"{API}/medication/export").status_code == 422
    signed_in.cookies.clear()
    assert client.get(f"{API}/medication/export", params=PERIOD).status_code == 401
