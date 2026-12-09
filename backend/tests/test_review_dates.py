"""A time the owner gives carries its time zone (review 2026-12, F-45)."""

from fastapi.testclient import TestClient

API = "/api/v1"


def test_a_source_dated_without_a_time_zone_is_refused(signed_in: TestClient) -> None:
    entry = {"kind": "journal", "title": "An invented entry", "text": "An invented line."}
    refused = signed_in.post(f"{API}/sources", json={**entry, "occurred_at": "2026-11-02T09:00:00"})
    assert refused.status_code == 422
    taken = signed_in.post(f"{API}/sources", json={**entry, "occurred_at": "2026-11-02T09:00:00Z"})
    assert taken.status_code == 201


def test_check_ins_are_not_listed_between_times_without_a_time_zone(
    signed_in: TestClient,
) -> None:
    for name in ("since", "until"):
        refused = signed_in.get(f"{API}/check-ins", params={name: "2026-11-02T09:00:00"})
        assert refused.status_code == 422, name
    listed = signed_in.get(
        f"{API}/check-ins",
        params={"since": "2026-11-02T09:00:00+01:00", "until": "2026-11-03T09:00:00Z"},
    )
    assert listed.status_code == 200
