"""Body signals: series, points and manual entry (M22-T1 and T3). Invented data only."""

import datetime
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from atlas.db.models import SignalPoint
from atlas.db.session import user_session
from atlas.signals import series as signals

API = "/api/v1"


def _series(client: TestClient, name: str = "Resting heart rate", unit: str = "bpm") -> Any:
    created = client.post(f"{API}/signals", json={"name": name, "unit": unit})
    assert created.status_code == 201, created.json()["error"]["code"]
    return created.json()


def _point(client: TestClient, key: str, at: str, value: float) -> Any:
    created = client.post(f"{API}/signals/{key}/points", json={"at": at, "value": value})
    assert created.status_code == 201, created.json()["error"]["code"]
    return created.json()


def test_signals_need_sign_in_and_the_csrf_token(client: TestClient, signed_in: TestClient) -> None:
    del signed_in.headers["x-csrf-token"]
    assert signed_in.post(f"{API}/signals", json={"name": "Steps"}).status_code == 403
    signed_in.cookies.clear()
    assert client.get(f"{API}/signals").status_code == 401
    assert client.get(f"{API}/signals/steps").status_code == 401


def test_a_series_made_by_hand_starts_on_and_its_key_says_nothing_of_its_name(
    signed_in: TestClient,
) -> None:
    made = _series(signed_in, "  Resting   heart rate ")
    assert made["name"] == "Resting heart rate"
    assert made["key"].startswith("custom_") and "heart" not in made["key"]
    assert (made["origin"], made["importer"], made["visible"]) == ("manual", None, True)
    assert (made["points"], made["first_at"], made["last_at"]) == (0, None, None)
    again = signed_in.post(f"{API}/signals", json={"name": "resting heart  RATE"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "series_exists"
    assert signed_in.post(f"{API}/signals", json={"name": "   "}).status_code == 422
    _series(signed_in, "Walks", "km")
    listed = signed_in.get(f"{API}/signals").json()["series"]
    assert [row["name"] for row in listed] == ["Resting heart rate", "Walks"]


def test_a_series_is_switched_renamed_and_removed(signed_in: TestClient) -> None:
    key = _series(signed_in)["key"]
    off = signed_in.patch(f"{API}/signals/{key}", json={"visible": False}).json()
    assert off["visible"] is False
    renamed = signed_in.patch(f"{API}/signals/{key}", json={"name": "Pulse at rest", "unit": ""})
    assert (renamed.json()["name"], renamed.json()["unit"], renamed.json()["key"]) == (
        "Pulse at rest",
        "",
        key,
    )
    assert signed_in.patch(f"{API}/signals/{key}", json={}).status_code == 422
    assert signed_in.patch(f"{API}/signals/nothing", json={"visible": True}).status_code == 404
    assert signed_in.get(f"{API}/signals/Not%20A%20Key").status_code == 422
    _point(signed_in, key, "2027-03-01T08:00:00+01:00", 61)
    assert signed_in.delete(f"{API}/signals/{key}").status_code == 204
    assert signed_in.get(f"{API}/signals").json()["series"] == []


def test_a_series_cannot_be_renamed_to_a_name_another_has(signed_in: TestClient) -> None:
    """An import finds its series by name; two of one name would share its points."""
    signed_in.post(f"{API}/signals", json={"name": "Sleep"})
    other = signed_in.post(f"{API}/signals", json={"name": "Sleep hours"}).json()
    taken = signed_in.patch(f"{API}/signals/{other['key']}", json={"name": " sleep "})
    assert taken.status_code == 409 and taken.json()["error"]["code"] == "series_exists"
    names = sorted(row["name"] for row in signed_in.get(f"{API}/signals").json()["series"])
    assert names == ["Sleep", "Sleep hours"]
    # Its own name in other capitals is no clash.
    same = signed_in.patch(f"{API}/signals/{other['key']}", json={"name": "SLEEP HOURS"})
    assert same.status_code == 200 and same.json()["name"] == "SLEEP HOURS"


def test_values_are_entered_by_hand_and_read_back_oldest_first(signed_in: TestClient) -> None:
    key = _series(signed_in)["key"]
    later = _point(signed_in, key, "2027-03-02T08:00:00+01:00", 58.5)
    _point(signed_in, key, "2027-03-01T08:00:00+01:00", 61)
    assert later["imported"] is False
    detail = signed_in.get(f"{API}/signals/{key}").json()
    assert [point["value"] for point in detail["values"]] == [61, 58.5]
    assert detail["points"] == 2
    assert detail["first_at"].startswith("2027-03-01T07:00:00")
    assert detail["last_at"].startswith("2027-03-02T07:00:00")
    since = signed_in.get(f"{API}/signals/{key}", params={"since": "2027-03-02T00:00:00+01:00"})
    assert [point["value"] for point in since.json()["values"]] == [58.5]
    newest = signed_in.get(f"{API}/signals/{key}", params={"limit": 1}).json()
    assert [point["value"] for point in newest["values"]] == [58.5]


def test_a_moment_holds_one_value(signed_in: TestClient, account: tuple[uuid.UUID, str]) -> None:
    key = _series(signed_in)["key"]
    first = _point(signed_in, key, "2027-03-01T08:00:00+01:00", 61)
    # The same moment written in another zone is the same moment.
    again = _point(signed_in, key, "2027-03-01T07:00:00Z", 64)
    assert again["id"] == first["id"] and again["value"] == 64
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(SignalPoint)) == 1
    assert signed_in.delete(f"{API}/signals/{key}/points/{first['id']}").status_code == 204
    assert signed_in.delete(f"{API}/signals/{key}/points/{first['id']}").status_code == 404
    assert signed_in.get(f"{API}/signals/{key}").json()["values"] == []


def test_a_value_must_be_a_number_with_a_time_that_has_a_zone(signed_in: TestClient) -> None:
    key = _series(signed_in)["key"]
    path = f"{API}/signals/{key}/points"
    assert signed_in.post(path, json={"at": "2027-03-01T08:00:00", "value": 1}).status_code == 422
    assert (
        signed_in.post(path, json={"at": "2027-03-01T08:00:00Z", "value": "x"}).status_code == 422
    )
    huge = signed_in.post(
        path, content='{"at": "2027-03-01T08:00:00Z", "value": 1e999}',
        headers={"content-type": "application/json"},
    )  # fmt: skip
    assert huge.status_code == 422
    assert (
        signed_in.post(
            f"{API}/signals/none/points", json={"at": "2027-03-01T08:00:00Z", "value": 1}
        ).status_code
        == 404
    )


def test_imported_readings_never_make_a_second_row_for_a_moment(
    user_id: uuid.UUID,
) -> None:
    at = datetime.datetime(2027, 3, 1, 11, tzinfo=datetime.UTC)
    day = datetime.timedelta(days=1)
    with user_session(user_id) as session:
        row = signals.ensure(
            session, user_id, key="steps", name="Steps", unit="count", importer="csv"
        )
        assert row.visible is False and row.origin == "import"
        first = signals.write_imported(session, row, [(at, 4000), (at + day, 5000)], None)
        # Read again, with one value changed, one moment twice and one new.
        second = signals.write_imported(
            session, row, [(at, 4000), (at + day, 5500), (at + 2 * day, 1), (at + 2 * day, 2)], None
        )
        assert (first, second) == (2, 1)
        values = [point.value for point in signals.points(session, row)]
        assert values == [4000, 5500, 2]
        # The same key again is the same series.
        assert (
            signals.ensure(session, user_id, key="steps", name="x", unit="", importer="csv").id
            == row.id
        )


def test_another_user_and_the_companion_see_no_signal(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    key = _series(signed_in)["key"]
    _point(signed_in, key, "2027-03-01T08:00:00Z", 61)
    with user_session(other_user_id) as session:
        for table in ("signal_series", "signal_points", "signal_imports"):
            assert session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0
            allowed = session.scalar(
                text("SELECT has_table_privilege('atlas_companion', :table, 'SELECT')"),
                {"table": table},
            )
            assert allowed is False, table
