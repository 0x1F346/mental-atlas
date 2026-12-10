"""Bringing a file of body signals in (M22-T2). Invented files only."""

import io
import uuid
import zipfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.db.models import Job, SignalImport, SignalPoint, SignalSeries
from atlas.db.session import user_session
from atlas.providers.base import Providers
from atlas.signals import imports
from atlas.signals.importers import IMPORTERS, Unreadable
from tests.conftest import run_pipeline

API = "/api/v1"
FILES = Path(__file__).resolve().parents[2] / "evals" / "fixtures" / "synthetic" / "signals"
EXPORT = (FILES / "export.xml").read_bytes()


def _send(
    client: TestClient,
    providers: Providers,
    data: bytes,
    importer: str = "apple_health",
    content_type: str = "text/xml",
    series_name: str | None = None,
) -> Any:
    """Bring one file in the way the page does, and let the worker read it."""
    made = client.post(
        f"{API}/signal-imports", json={"importer": importer, "content_type": content_type}
    )
    assert made.status_code == 201, made.json()["error"]["code"]
    body = made.json()
    assert body["status"] == "waiting" and body["upload"]["url"]
    with user_session(_owner(client)) as session:
        key = session.get(SignalImport, uuid.UUID(body["id"])).file_key  # type: ignore[union-attr]
    assert key is not None
    providers.blobs.put(key, data, content_type)
    sent = client.post(
        f"{API}/signal-imports/{body['id']}/complete",
        json={"series_name": series_name} if series_name else {},
    )
    assert sent.status_code == 202, sent.json()["error"]["code"]
    assert sent.json()["status"] == "queued"
    run_pipeline(providers)
    listed = client.get(f"{API}/signal-imports").json()["imports"]
    found = next(row for row in listed if row["id"] == body["id"])
    assert providers.blobs.head(key) is None  # the file is never kept
    return found


def _owner(client: TestClient) -> uuid.UUID:
    return uuid.UUID(client.get(f"{API}/auth/me").json()["id"])


def _count(user_id: uuid.UUID) -> int:
    with user_session(user_id) as session:
        return session.scalar(select(func.count()).select_from(SignalPoint)) or 0


def test_an_invented_health_export_imports_twice_with_no_duplicate_points(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    first = _send(signed_in, providers, EXPORT)
    assert first["status"] == "done" and first["error"] is None
    assert first["points_read"] == first["points_added"] > 0
    assert first["range_from"] < first["range_to"]
    held = _count(account[0])
    assert held == first["points_added"]

    second = _send(signed_in, providers, EXPORT)
    assert second["status"] == "done"
    assert second["points_read"] == first["points_read"]
    assert second["points_added"] == 0
    assert _count(account[0]) == held


def test_the_export_becomes_a_value_a_day_for_each_known_measure(
    signed_in: TestClient, providers: Providers
) -> None:
    _send(signed_in, providers, EXPORT)
    listed = {row["key"]: row for row in signed_in.get(f"{API}/signals").json()["series"]}
    assert set(listed) == {
        "steps", "heart_rate", "resting_heart_rate", "sleep_hours", "weight", "cycle_flow"
    }  # fmt: skip
    # What an import brings starts switched off: the owner chooses what is charted.
    assert all(row["origin"] == "import" and not row["visible"] for row in listed.values())
    assert listed["steps"]["points"] == 14
    assert listed["sleep_hours"]["points"] == 14
    assert listed["weight"]["points"] == 2
    assert listed["cycle_flow"]["points"] == 3
    nights = signed_in.get(f"{API}/signals/sleep_hours").json()["values"]
    # 3 h 40 min and 3 h 20 min asleep; the time in bed is not sleep.
    assert {point["value"] for point in nights} == {7.0}


def test_a_zipped_export_reads_the_same(signed_in: TestClient, providers: Providers) -> None:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("apple_health_export/export.xml", EXPORT)
        archive.writestr("apple_health_export/export_cda.xml", "<ClinicalDocument/>")
    plain = _send(signed_in, providers, EXPORT)
    zipped = _send(signed_in, providers, packed.getvalue(), content_type="application/zip")
    assert zipped["status"] == "done"
    assert zipped["points_read"] == plain["points_read"] and zipped["points_added"] == 0


def test_a_csv_file_makes_a_series_for_each_name_and_adds_to_one_made_by_hand(
    signed_in: TestClient, providers: Providers
) -> None:
    by_hand = signed_in.post(f"{API}/signals", json={"name": "coffee", "unit": "cups"}).json()
    done = _send(signed_in, providers, (FILES / "readings.csv").read_bytes(), "csv", "text/csv")
    assert done["status"] == "done" and done["points_added"] == 20
    listed = {row["name"]: row for row in signed_in.get(f"{API}/signals").json()["series"]}
    assert set(listed) == {"coffee", "Time outside"}
    assert listed["coffee"]["key"] == by_hand["key"] and listed["coffee"]["points"] == 10
    assert listed["coffee"]["origin"] == "manual" and listed["coffee"]["visible"]
    outside = listed["Time outside"]
    assert outside["key"].startswith("custom_") and outside["unit"] == "minutes"
    assert outside["origin"] == "import" and not outside["visible"]
    again = _send(signed_in, providers, (FILES / "readings.csv").read_bytes(), "csv", "text/csv")
    assert again["points_added"] == 0


def test_a_csv_file_with_no_series_column_goes_to_the_series_the_owner_names(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    data = (FILES / "one_series.csv").read_bytes()
    unnamed = _send(signed_in, providers, data, "csv", "text/csv")
    assert unnamed["status"] == "failed" and unnamed["error"] == "csv_needs_series"
    named = _send(signed_in, providers, data, "csv", "text/csv", series_name="Temperature")
    assert named["status"] == "done" and named["points_added"] == 7
    with user_session(account[0]) as session:
        assert session.scalar(select(SignalSeries.name)) == "Temperature"
        # The owner's word for the series is not left on the finished job.
        payloads = session.scalars(select(Job.payload)).all()
    assert payloads and all("series_name" not in payload for payload in payloads)


@pytest.mark.parametrize(
    ("data", "importer", "content_type", "code"),
    [
        (b"<NotHealth><Record/></NotHealth>", "apple_health", "text/xml", "not_a_health_export"),
        (b"<HealthData><Record", "apple_health", "text/xml", "not_a_health_export"),
        (b"not a zip", "apple_health", "application/zip", "not_a_health_export"),
        (b"<HealthData></HealthData>", "apple_health", "text/xml", "nothing_to_import"),
        (b"day,amount\n2026-02-01,3\n", "csv", "text/csv", "csv_needs_time_and_value"),
        (b"date,value,series\nsoon,many,Coffee\n", "csv", "text/csv", "nothing_to_import"),
    ],
)
def test_a_file_that_cannot_be_read_fails_with_a_code_and_writes_nothing(
    signed_in: TestClient,
    providers: Providers,
    account: tuple[uuid.UUID, str],
    data: bytes,
    importer: str,
    content_type: str,
    code: str,
) -> None:
    done = _send(signed_in, providers, data, importer, content_type)
    assert done["status"] == "failed" and done["error"] == code
    assert done["points_added"] == 0 and _count(account[0]) == 0
    assert signed_in.get(f"{API}/signals").json()["series"] == []


def test_an_export_with_entity_tricks_is_refused(tmp_path: Path) -> None:
    bomb = tmp_path / "export.xml"
    bomb.write_text(
        '<?xml version="1.0"?><!DOCTYPE HealthData [<!ENTITY a "aaaaaaaaaa">'
        + "".join(f'<!ENTITY {chr(98 + i)} "{("&" + chr(97 + i) + ";") * 10}">' for i in range(8))
        + ']><HealthData><Record type="&i;"/></HealthData>'
    )
    with pytest.raises(Unreadable):
        list(IMPORTERS["apple_health"].read(bomb))


def test_an_import_is_refused_before_any_file_when_it_is_the_wrong_kind(
    signed_in: TestClient, providers: Providers
) -> None:
    wrong = signed_in.post(
        f"{API}/signal-imports", json={"importer": "csv", "content_type": "image/png"}
    )
    assert wrong.status_code == 415
    unknown = signed_in.post(
        f"{API}/signal-imports", json={"importer": "fitbit", "content_type": "text/csv"}
    )
    assert unknown.status_code == 422
    made = signed_in.post(
        f"{API}/signal-imports", json={"importer": "csv", "content_type": "text/csv"}
    ).json()
    early = signed_in.post(f"{API}/signal-imports/{made['id']}/complete", json={})
    assert early.status_code == 409 and early.json()["error"]["code"] == "file_missing"
    missing = signed_in.post(f"{API}/signal-imports/{uuid.uuid4()}/complete", json={})
    assert missing.status_code == 404


def test_an_import_cannot_be_sent_twice(signed_in: TestClient, providers: Providers) -> None:
    done = _send(signed_in, providers, (FILES / "readings.csv").read_bytes(), "csv", "text/csv")
    again = signed_in.post(f"{API}/signal-imports/{done['id']}/complete", json={})
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "import_already_sent"


def test_one_owner_never_sees_anothers_import(
    signed_in: TestClient, providers: Providers, other_user_id: uuid.UUID
) -> None:
    _send(signed_in, providers, EXPORT)
    with user_session(other_user_id) as session:
        assert imports.listing(session) == []
        assert session.scalar(select(func.count()).select_from(SignalPoint)) == 0
