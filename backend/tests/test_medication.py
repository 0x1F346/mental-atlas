"""Medication and supplements: substances, regimens, intake and labs (M21-T1).
Invented data only."""

import datetime
import threading
import time
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text

from atlas.db.models import IntakeEvent, LabResult
from atlas.db.session import user_session
from atlas.medication import intake
from atlas.providers.base import Providers

API = "/api/v1"
DAY = "2027-03-01T00:00:00+01:00"  # A Monday, at the owner's own midnight.
DAILY = {"kind": "daily", "times": ["08:00", "21:30"]}


def _substance(client: TestClient, name: str = "Inventol", **body: object) -> dict[str, object]:
    created = client.post(f"{API}/substances", json={"name": name, **body})
    assert created.status_code == 201, created.json()["error"]["code"]
    stored: dict[str, object] = created.json()
    return stored


def _regimen(client: TestClient, substance_id: object, **body: object) -> Any:
    body.setdefault("dose_text", "one tablet")
    body.setdefault("schedule", DAILY)
    body.setdefault("started_on", "2027-02-01")
    created = client.post(f"{API}/regimens", json={"substance_id": substance_id, **body})
    assert created.status_code == 201, created.json()["error"]["code"]
    return created.json()


def _today(client: TestClient, day_start: str = DAY) -> Any:
    got = client.get(f"{API}/intake/today", params={"day_start": day_start})
    assert got.status_code == 200
    return got.json()


# --- Sign-in ------------------------------------------------------------------


def test_medication_needs_sign_in_and_the_csrf_token(
    client: TestClient, signed_in: TestClient
) -> None:
    del signed_in.headers["x-csrf-token"]
    assert signed_in.post(f"{API}/substances", json={"name": "Inventol"}).status_code == 403
    signed_in.cookies.clear()
    for path in ("substances", "regimens", "intake/today", "labs"):
        assert client.get(f"{API}/{path}").status_code == 401, path


# --- Substances ---------------------------------------------------------------


def test_a_substance_is_stored_and_listed_by_name(signed_in: TestClient) -> None:
    _substance(signed_in, "  Zincal  ", kind="supplement", form="drops")
    _substance(signed_in, "aldomir")
    listed = signed_in.get(f"{API}/substances").json()["substances"]
    assert [row["name"] for row in listed] == ["aldomir", "Zincal"]
    assert listed[1]["kind"] == "supplement" and listed[1]["form"] == "drops"
    assert listed[0]["kind"] == "medication"


def test_a_name_is_on_the_list_once_whatever_the_capitals(signed_in: TestClient) -> None:
    first = _substance(signed_in, "Inventol")
    again = signed_in.post(f"{API}/substances", json={"name": "inventol"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "substance_exists"
    other = _substance(signed_in, "Otherol")
    renamed = signed_in.patch(f"{API}/substances/{other['id']}", json={"name": "INVENTOL"})
    assert renamed.status_code == 409
    same = signed_in.patch(f"{API}/substances/{first['id']}", json={"name": "INVENTOL"})
    assert same.status_code == 200 and same.json()["name"] == "INVENTOL"


def test_a_substance_is_refused_without_a_name_or_with_an_unknown_kind(
    signed_in: TestClient,
) -> None:
    assert signed_in.post(f"{API}/substances", json={"name": "   "}).status_code == 422
    unknown = signed_in.post(f"{API}/substances", json={"name": "X", "kind": "drug"})
    assert unknown.status_code == 422
    assert (
        signed_in.patch(f"{API}/substances/{uuid.uuid4()}", json={"form": "x"}).status_code == 404
    )
    made = _substance(signed_in)
    assert signed_in.patch(f"{API}/substances/{made['id']}", json={}).status_code == 422


# --- Regimens -----------------------------------------------------------------


def test_the_dose_is_kept_exactly_as_typed(signed_in: TestClient) -> None:
    substance = _substance(signed_in)
    typed = "  ½ of a 20mg tablet,  then 1 & 1/2  "
    regimen = _regimen(signed_in, substance["id"], dose_text=typed)
    assert regimen["dose_text"] == typed
    assert signed_in.get(f"{API}/regimens").json()["regimens"][0]["dose_text"] == typed
    empty = signed_in.post(
        f"{API}/regimens",
        json={
            "substance_id": substance["id"],
            "dose_text": "  ",
            "schedule": DAILY,
            "started_on": "2027-02-01",
        },
    )
    assert empty.status_code == 422 and empty.json()["error"]["code"] == "dose_missing"


def test_a_schedule_is_daily_weekly_or_as_needed(signed_in: TestClient) -> None:
    substance = _substance(signed_in)
    daily = _regimen(
        signed_in, substance["id"], schedule={"kind": "daily", "times": ["21:00", "08:00", "08:00"]}
    )
    assert daily["schedule"] == {"kind": "daily", "times": ["08:00", "21:00"], "weekdays": []}
    weekly = _regimen(
        signed_in,
        substance["id"],
        schedule={"kind": "weekly", "times": ["09:00"], "weekdays": [4, 0]},
    )
    assert weekly["schedule"]["weekdays"] == [0, 4]
    needed = _regimen(
        signed_in, substance["id"], schedule={"kind": "as_needed", "times": ["09:00"]}
    )
    assert needed["schedule"] == {"kind": "as_needed", "times": [], "weekdays": []}

    def refused(schedule: dict[str, object]) -> int:
        return signed_in.post(
            f"{API}/regimens",
            json={
                "substance_id": substance["id"],
                "dose_text": "one",
                "schedule": schedule,
                "started_on": "2027-02-01",
            },
        ).status_code

    assert refused({"kind": "daily", "times": []}) == 422
    assert refused({"kind": "daily", "times": ["25:00"]}) == 422
    assert refused({"kind": "weekly", "times": ["08:00"]}) == 422
    assert refused({"kind": "weekly", "times": ["08:00"], "weekdays": [7]}) == 422
    assert refused({"kind": "hourly"}) == 422


def test_ending_a_regimen_keeps_it_and_it_can_run_again(signed_in: TestClient) -> None:
    substance = _substance(signed_in)
    regimen = _regimen(signed_in, substance["id"])
    path = f"{API}/regimens/{regimen['id']}"
    ended = signed_in.patch(path, json={"ended_on": "2027-02-20"}).json()
    assert ended["ended_on"] == "2027-02-20"
    assert [row["id"] for row in signed_in.get(f"{API}/regimens").json()["regimens"]] == [
        regimen["id"]
    ]
    before = signed_in.patch(path, json={"ended_on": "2027-01-01"})
    assert before.status_code == 422 and before.json()["error"]["code"] == "dates_out_of_order"
    again = signed_in.patch(path, json={"ended_on": None}).json()
    assert again["ended_on"] is None
    assert signed_in.patch(path, json={}).status_code == 422


def test_a_change_of_dose_is_a_new_regimen_and_the_earlier_one_stays(
    signed_in: TestClient,
) -> None:
    substance = _substance(signed_in)
    earlier = _regimen(signed_in, substance["id"], dose_text="one tablet")
    later = _regimen(
        signed_in,
        substance["id"],
        dose_text="two tablets",
        started_on="2027-03-10",
        replaces=earlier["id"],
    )
    listed = signed_in.get(f"{API}/regimens").json()["regimens"]
    assert [(row["id"], row["dose_text"], row["ended_on"]) for row in listed] == [
        (later["id"], "two tablets", None),
        (earlier["id"], "one tablet", "2027-03-09"),
    ]
    other = _substance(signed_in, "Otherol")
    wrong = signed_in.post(
        f"{API}/regimens",
        json={
            "substance_id": other["id"],
            "dose_text": "one",
            "schedule": DAILY,
            "started_on": "2027-03-10",
            "replaces": later["id"],
        },
    )
    assert wrong.status_code == 422 and wrong.json()["error"]["code"] == "not_the_same_substance"


def test_a_regimen_names_its_substance_and_goes_with_it(signed_in: TestClient) -> None:
    substance = _substance(signed_in, "Inventol", kind="hormone")
    regimen = _regimen(
        signed_in, substance["id"], reason_text=" For sleep. ", prescriber="Dr Example"
    )
    assert regimen["substance_name"] == "Inventol" and regimen["substance_kind"] == "hormone"
    assert regimen["reason_text"] == "For sleep." and regimen["prescriber"] == "Dr Example"
    missing = signed_in.post(
        f"{API}/regimens",
        json={
            "substance_id": str(uuid.uuid4()),
            "dose_text": "one",
            "schedule": DAILY,
            "started_on": "2027-02-01",
        },
    )
    assert missing.status_code == 404
    assert signed_in.delete(f"{API}/substances/{substance['id']}").status_code == 204
    assert signed_in.get(f"{API}/regimens").json()["regimens"] == []


# --- The list for a day ---------------------------------------------------------


def test_the_day_lists_what_is_due_in_order_of_time(signed_in: TestClient) -> None:
    morning = _regimen(signed_in, _substance(signed_in, "Zincal")["id"])
    _regimen(
        signed_in,
        _substance(signed_in, "Aldomir")["id"],
        schedule={"kind": "weekly", "times": ["08:00"], "weekdays": [0]},
        dose_text="5 drops",
    )
    day = _today(signed_in)
    assert day["day"] == "2027-03-01"
    assert [(slot["time"], slot["substance_name"], slot["dose_text"]) for slot in day["slots"]] == [
        ("08:00", "Aldomir", "5 drops"),
        ("08:00", "Zincal", "one tablet"),
        ("21:30", "Zincal", "one tablet"),
    ]
    assert all(slot["intake"] is None for slot in day["slots"])
    # The moment is the owner's clock time on their own day.
    assert datetime.datetime.fromisoformat(str(day["slots"][0]["due_at"])) == datetime.datetime(
        2027, 3, 1, 7, tzinfo=datetime.UTC
    )
    tuesday = _today(signed_in, "2027-03-02T00:00:00+01:00")
    assert [slot["substance_name"] for slot in tuesday["slots"]] == ["Zincal", "Zincal"]
    assert morning["id"] == tuesday["slots"][0]["regimen_id"]


def test_a_regimen_is_due_only_from_its_first_day_to_its_last(signed_in: TestClient) -> None:
    substance = _substance(signed_in)
    _regimen(signed_in, substance["id"], started_on="2027-03-01", ended_on="2027-03-02")
    assert _today(signed_in, "2027-02-28T00:00:00+01:00")["slots"] == []
    assert len(_today(signed_in, "2027-03-01T00:00:00+01:00")["slots"]) == 2
    assert len(_today(signed_in, "2027-03-02T00:00:00+01:00")["slots"]) == 2
    assert _today(signed_in, "2027-03-03T00:00:00+01:00")["slots"] == []


def test_a_dose_is_logged_changed_and_taken_back(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    user_id = account[0]
    _regimen(signed_in, _substance(signed_in)["id"])
    slot = _today(signed_in)["slots"][0]
    body = {"regimen_id": slot["regimen_id"], "due_at": slot["due_at"], "outcome": "taken"}
    logged = signed_in.post(f"{API}/intake", json=body)
    assert logged.status_code == 201
    shown = _today(signed_in)["slots"]
    assert shown[0]["intake"]["outcome"] == "taken" and shown[1]["intake"] is None
    # Logging it again changes the one row.
    changed = signed_in.post(
        f"{API}/intake", json={**body, "outcome": "late", "note": " after lunch "}
    )
    assert changed.json()["id"] == logged.json()["id"]
    assert changed.json()["outcome"] == "late" and changed.json()["note"] == "after lunch"
    with user_session(user_id) as session:
        assert session.query(IntakeEvent).count() == 1
    assert signed_in.delete(f"{API}/intake/{logged.json()['id']}").status_code == 204
    assert _today(signed_in)["slots"][0]["intake"] is None
    assert signed_in.delete(f"{API}/intake/{logged.json()['id']}").status_code == 404
    unknown = signed_in.post(f"{API}/intake", json={**body, "outcome": "missed"})
    assert unknown.status_code == 422
    nowhere = signed_in.post(f"{API}/intake", json={**body, "regimen_id": str(uuid.uuid4())})
    assert nowhere.status_code == 404


def test_a_dose_logged_before_a_change_of_dose_that_day_stays_on_the_day(
    signed_in: TestClient,
) -> None:
    """The morning dose is logged, and at noon a new dose is recorded from today. The
    earlier regimen then ends yesterday; what was logged this morning must still show,
    and the new regimen must not ask for the morning dose again."""
    substance = _substance(signed_in)
    earlier = _regimen(signed_in, substance["id"], dose_text="one tablet")
    morning = _today(signed_in)["slots"][0]
    assert (morning["time"], morning["regimen_id"]) == ("08:00", earlier["id"])
    taken = {"regimen_id": earlier["id"], "due_at": morning["due_at"], "outcome": "taken"}
    assert signed_in.post(f"{API}/intake", json=taken).status_code == 201
    beside = {"regimen_id": earlier["id"], "outcome": "taken", "at": DAY}
    assert signed_in.post(f"{API}/intake", json=beside).status_code == 201
    later = _regimen(
        signed_in,
        substance["id"],
        dose_text="two tablets",
        started_on="2027-03-01",
        replaces=earlier["id"],
    )
    today = _today(signed_in)
    assert [
        (slot["time"], slot["regimen_id"], slot["dose_text"], bool(slot["intake"]))
        for slot in today["slots"]
    ] == [
        ("08:00", earlier["id"], "one tablet", True),
        ("21:30", later["id"], "two tablets", False),
    ]
    # What was logged beside the times that morning is kept in sight too.
    assert [(row["regimen_id"], len(row["intakes"])) for row in today["as_needed"]] == [
        (earlier["id"], 1)
    ]
    # The day before is as it was, and the day after belongs to the new dose alone.
    before = _today(signed_in, "2027-02-28T00:00:00+01:00")["slots"]
    assert {slot["regimen_id"] for slot in before} == {earlier["id"]}
    after = _today(signed_in, "2027-03-02T00:00:00+01:00")["slots"]
    assert [(slot["time"], slot["regimen_id"]) for slot in after] == [
        ("08:00", later["id"]),
        ("21:30", later["id"]),
    ]


def test_a_regimen_made_and_replaced_on_one_day_does_not_ask_twice(signed_in: TestClient) -> None:
    substance = _substance(signed_in)
    first = _regimen(signed_in, substance["id"], started_on="2027-03-01")
    morning = _today(signed_in)["slots"][0]
    taken = {"regimen_id": first["id"], "due_at": morning["due_at"], "outcome": "taken"}
    assert signed_in.post(f"{API}/intake", json=taken).status_code == 201
    second = _regimen(
        signed_in,
        substance["id"],
        dose_text="two tablets",
        started_on="2027-03-01",
        replaces=first["id"],
    )
    mornings = [slot for slot in _today(signed_in)["slots"] if slot["time"] == "08:00"]
    assert [(slot["regimen_id"], bool(slot["intake"])) for slot in mornings] == [
        (first["id"], True)
    ]
    assert second["id"] != first["id"]


def test_a_regimen_that_ends_today_does_not_answer_for_another_that_runs_beside_it(
    signed_in: TestClient,
) -> None:
    """Two regimens of one substance at the same times, neither replacing the other:
    logging one must not hide the other's dose."""
    substance = _substance(signed_in)
    one = _regimen(signed_in, substance["id"], dose_text="one tablet", ended_on="2027-03-01")
    other = _regimen(signed_in, substance["id"], dose_text="half a tablet")
    morning = next(slot for slot in _today(signed_in)["slots"] if slot["regimen_id"] == one["id"])
    taken = {"regimen_id": one["id"], "due_at": morning["due_at"], "outcome": "taken"}
    assert signed_in.post(f"{API}/intake", json=taken).status_code == 201
    mornings = [slot for slot in _today(signed_in)["slots"] if slot["time"] == "08:00"]
    assert sorted((slot["regimen_id"], bool(slot["intake"])) for slot in mornings) == sorted(
        [(one["id"], True), (other["id"], False)]
    )


def test_two_taps_on_one_dose_that_arrive_together_make_one_row(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    """The second tap waits for the first and then changes its row; it is not refused."""
    user_id = account[0]
    regimen = _regimen(signed_in, _substance(signed_in)["id"])
    due = datetime.datetime.fromisoformat(_today(signed_in)["slots"][0]["due_at"])
    regimen_id = uuid.UUID(regimen["id"])
    failed: list[BaseException] = []

    def second_tap() -> None:
        try:
            with user_session(user_id) as session:
                intake.log(session, user_id, regimen_id=regimen_id, outcome="late", due_at=due)
        except BaseException as error:
            failed.append(error)

    with user_session(user_id) as session:
        intake.log(session, user_id, regimen_id=regimen_id, outcome="taken", due_at=due)
        tap = threading.Thread(target=second_tap)
        tap.start()
        time.sleep(0.5)  # The second tap is now waiting on the first one's row.
    tap.join(timeout=10)
    assert not tap.is_alive() and failed == []
    with user_session(user_id) as session:
        rows = session.query(IntakeEvent).all()
        assert [row.outcome for row in rows] == ["late"]


def test_a_dose_taken_as_needed_is_a_row_each_time(signed_in: TestClient) -> None:
    regimen = _regimen(signed_in, _substance(signed_in)["id"], schedule={"kind": "as_needed"})
    for hour in ("09", "15"):
        logged = signed_in.post(
            f"{API}/intake",
            json={
                "regimen_id": regimen["id"],
                "outcome": "taken",
                "at": f"2027-03-01T{hour}:00:00+01:00",
            },
        )
        assert logged.status_code == 201
    day = _today(signed_in)
    assert day["slots"] == []
    (entry,) = day["as_needed"]
    assert [row["outcome"] for row in entry["intakes"]] == ["taken", "taken"]
    assert _today(signed_in, "2027-03-02T00:00:00+01:00")["as_needed"][0]["intakes"] == []


def test_nothing_about_a_day_says_missed_or_counts(signed_in: TestClient) -> None:
    """Rule 17: a dose with nothing logged is shown with nothing."""
    _regimen(signed_in, _substance(signed_in)["id"])
    day = _today(signed_in, "2027-02-10T00:00:00+01:00")
    assert set(day) == {"day", "slots", "as_needed"}
    assert set(day["slots"][0]) == {
        "regimen_id", "substance_name", "dose_text", "time", "due_at", "intake",
    }  # fmt: skip


def test_the_day_can_be_named_beside_its_midnight(signed_in: TestClient) -> None:
    """A browser sends its midnight in UTC; the date on the owner's calendar says
    which day of the week it is."""
    _regimen(
        signed_in,
        _substance(signed_in)["id"],
        schedule={"kind": "weekly", "times": ["08:00"], "weekdays": [0]},
    )
    got = signed_in.get(
        f"{API}/intake/today", params={"day_start": "2027-02-28T23:00:00Z", "day": "2027-03-01"}
    ).json()
    assert got["day"] == "2027-03-01" and len(got["slots"]) == 1
    assert got["slots"][0]["due_at"].startswith("2027-03-01T07:00:00")


def test_home_has_a_card_while_a_dose_of_today_has_nothing_logged(
    signed_in: TestClient,
) -> None:
    params = {"day_start": "2027-02-28T23:00:00Z", "today": "2027-03-01"}

    def cards() -> list[dict[str, object]]:
        found: list[dict[str, object]] = signed_in.get(f"{API}/home", params=params).json()["cards"]
        return [card for card in found if card["href"] == "/medication"]

    assert cards() == []
    _regimen(signed_in, _substance(signed_in)["id"], schedule={"kind": "daily", "times": ["08:00"]})
    (card,) = cards()
    assert (card["title"], card["detail"]) == ("Medication", "For today")
    slot = signed_in.get(
        f"{API}/intake/today", params={"day_start": params["day_start"], "day": params["today"]}
    ).json()["slots"][0]
    signed_in.post(
        f"{API}/intake",
        json={"regimen_id": slot["regimen_id"], "due_at": slot["due_at"], "outcome": "skipped"},
    )
    assert cards() == []


# --- Labs ---------------------------------------------------------------------


def test_a_lab_result_is_kept_as_typed_and_listed_latest_first(signed_in: TestClient) -> None:
    older = signed_in.post(
        f"{API}/labs",
        json={"at": "2027-01-05T09:00:00+00:00", "name": "Invented level", "value": "<0.5"},
    )
    assert older.status_code == 201 and older.json()["upload"] is None
    newer = signed_in.post(
        f"{API}/labs",
        json={
            "at": "2027-02-05T09:00:00+00:00",
            "name": " Invented level ",
            "value": "4,2",
            "unit": "u/l",
            "range_text": "3 to 5",
        },
    ).json()
    assert (newer["name"], newer["value"], newer["range_text"]) == (
        "Invented level",
        "4,2",
        "3 to 5",
    )
    listed = signed_in.get(f"{API}/labs").json()["results"]
    assert [row["id"] for row in listed] == [newer["id"], older.json()["id"]]
    assert (
        signed_in.post(f"{API}/labs", json={"at": "2027-01-05T09:00:00Z", "name": " "}).status_code
        == 422
    )
    assert signed_in.delete(f"{API}/labs/{newer['id']}").status_code == 204
    assert signed_in.delete(f"{API}/labs/{newer['id']}").status_code == 404


def test_a_file_can_be_attached_to_a_lab_result_and_goes_with_it(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    body = {"at": "2027-01-05T09:00:00+00:00", "name": "Invented panel"}
    wrong = signed_in.post(f"{API}/labs", json={**body, "content_type": "text/html"})
    assert wrong.status_code == 415
    made = signed_in.post(f"{API}/labs", json={**body, "content_type": "application/pdf"}).json()
    assert made["upload"]["headers"] == {"Content-Type": "application/pdf"}
    # Until the file arrives there is no link.
    assert made["file_url"] is None
    with user_session(user_id) as session:
        stored = session.get(LabResult, uuid.UUID(made["id"]))
        assert stored is not None and stored.file_key is not None
        key = stored.file_key
    assert key == f"labs/{user_id}/{made['id']}/file"
    providers.blobs.put(key, b"%PDF invented", "application/pdf")
    (listed,) = signed_in.get(f"{API}/labs").json()["results"]
    assert listed["file_url"] and listed["file_mime"] == "application/pdf"
    assert signed_in.delete(f"{API}/labs/{made['id']}").status_code == 204
    assert providers.blobs.head(key) is None


# --- Whose it is ----------------------------------------------------------------


def test_another_user_sees_none_of_it(signed_in: TestClient, other_user_id: uuid.UUID) -> None:
    regimen = _regimen(signed_in, _substance(signed_in)["id"])
    signed_in.post(f"{API}/intake", json={"regimen_id": regimen["id"], "outcome": "taken"})
    with user_session(other_user_id) as session:
        for table in ("substances", "regimens", "intake_events", "lab_results"):
            assert session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0


def test_the_companion_role_cannot_read_medication(
    signed_in: TestClient, user_id: uuid.UUID
) -> None:
    with user_session(user_id) as session:
        for table in ("substances", "regimens", "intake_events", "lab_results"):
            allowed = session.scalar(
                text("SELECT has_table_privilege('atlas_companion', :table, 'SELECT')"),
                {"table": table},
            )
            assert allowed is False, table
