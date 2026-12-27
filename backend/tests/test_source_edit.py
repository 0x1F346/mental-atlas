"""M6F-T3: a source's title and date can be changed, and the atlas follows the date."""

import datetime

from fastapi.testclient import TestClient

from atlas.analysis.kinds import KINDS
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_sources_api import API, create_text

LATER = "2026-05-20T12:00:00+00:00"


def _first_landmark(client: TestClient) -> dict[str, object]:
    landmarks = client.get(f"{API}/map").json()["landmarks"]
    found: dict[str, object] = next(
        item for item in landmarks if not item["is_self"] and item["first_seen_at"]
    )
    return found


def test_the_title_changes_at_once(signed_in: TestClient, providers: Providers) -> None:
    source_id = create_text(signed_in)
    response = signed_in.patch(f"{API}/sources/{source_id}", json={"title": "A better title"})
    assert response.status_code == 200
    assert response.json()["title"] == "A better title"
    assert response.json()["occurred_at"].startswith("2026-03-02")


def test_a_new_date_moves_first_and_last_seen(signed_in: TestClient, providers: Providers) -> None:
    source_id = create_text(signed_in)
    run_pipeline(providers)
    before = _first_landmark(signed_in)
    assert str(before["first_seen_at"]).startswith("2026-03-02")

    response = signed_in.patch(f"{API}/sources/{source_id}", json={"occurred_at": LATER})
    assert response.status_code == 200
    assert response.json()["occurred_at"].startswith("2026-05-20")
    # The job that moves the atlas rows, and the analysis jobs it queues (M17).
    assert run_pipeline(providers) == 1 + len(KINDS)

    after = next(
        item
        for item in signed_in.get(f"{API}/map").json()["landmarks"]
        if item["id"] == before["id"]
    )
    assert str(after["first_seen_at"]).startswith("2026-05-20")
    assert str(after["last_seen_at"]).startswith("2026-05-20")
    quotes = signed_in.get(f"{API}/nodes/{before['id']}/evidence").json()["items"]
    assert quotes and all(str(q["said_at"]).startswith("2026-05-20") for q in quotes)
    assert before["evidence_count"] == after["evidence_count"]


def test_the_same_date_queues_nothing(signed_in: TestClient, providers: Providers) -> None:
    source_id = create_text(signed_in)
    run_pipeline(providers)
    same = signed_in.get(f"{API}/sources/{source_id}").json()["occurred_at"]
    assert (
        signed_in.patch(f"{API}/sources/{source_id}", json={"occurred_at": same}).status_code == 200
    )
    assert run_pipeline(providers) == 0


def test_an_empty_change_or_a_date_without_a_zone_is_refused(
    signed_in: TestClient, providers: Providers
) -> None:
    source_id = create_text(signed_in)
    assert signed_in.patch(f"{API}/sources/{source_id}", json={}).status_code == 422
    naive = datetime.datetime(2026, 5, 20, 12, 0).isoformat()
    response = signed_in.patch(f"{API}/sources/{source_id}", json={"occurred_at": naive})
    assert response.status_code == 422


def test_another_user_cannot_change_it(
    signed_in: TestClient, client: TestClient, providers: Providers
) -> None:
    source_id = create_text(signed_in)
    client.cookies.clear()
    assert client.patch(f"{API}/sources/{source_id}", json={"title": "x"}).status_code in (401, 403)
