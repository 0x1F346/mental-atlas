"""Atlas views (M18): what the analysis jobs found, on the map and in its lists.
Invented data only."""

import json
import uuid
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.db.models import Node
from atlas.db.session import user_session
from atlas.graph.territory import PADDING, hull, outline
from atlas.providers.base import Providers
from tests.conftest import run_pipeline

API = "/api/v1"
FIXTURE = Path(__file__).parents[2] / "evals" / "analysis" / "reviews_and_calls.json"


def build(client: TestClient, providers: Providers) -> dict[str, Any]:
    """The scorecard's invented graph, through the real pipeline and its analysis jobs."""
    fixture: dict[str, Any] = json.loads(FIXTURE.read_text())
    for source in fixture["sources"]:
        response = client.post(
            f"{API}/sources",
            json={
                "kind": "test_data",
                "title": source["title"],
                "occurred_at": source["occurred_at"],
                "test_data": source["data"],
            },
        )
        assert response.status_code == 201, response.json()
        run_pipeline(providers)
    return fixture


def map_of(client: TestClient) -> dict[str, Any]:
    response = client.get(f"{API}/map")
    assert response.status_code == 200
    return dict(response.json())


def test_an_outline_holds_every_point_with_room_to_spare() -> None:
    points = [(100.0, 100.0), (200.0, 100.0), (150.0, 180.0), (150.0, 120.0)]
    shape = outline(points)
    assert shape == outline(points) and len(shape) >= 6
    xs, ys = [x for x, _ in shape], [y for _, y in shape]
    assert min(xs) == 100 - PADDING and max(xs) == 200 + PADDING
    assert min(ys) == 100 - PADDING and max(ys) == 180 + PADDING
    # Convex: the hull of the outline is the outline.
    assert sorted(hull(shape)) == sorted(shape)
    assert hull([(1.0, 1.0), (2.0, 2.0)]) == [(1.0, 1.0), (2.0, 2.0)]


def test_the_map_carries_territories_and_routes(
    signed_in: TestClient, providers: Providers
) -> None:
    fixture = build(signed_in, providers)
    document = map_of(signed_in)
    marks = {mark["id"]: mark for mark in document["landmarks"]}

    expected = {tuple(sorted(theme)) for theme in fixture["expected"]["themes"]}
    territories = document["territories"]
    assert {
        tuple(sorted(marks[i]["name"] for i in t["member_ids"])) for t in territories
    } == expected
    for territory in territories:
        members = [marks[i] for i in territory["member_ids"]]
        # A theme lies inside one life area and is a grouping nobody stated.
        assert {m["life_area"] for m in members} == {territory["life_area"]}
        assert territory["is_hypothesis"] and territory["status_line"].startswith("Hypothesis")
        assert territory["name"]
        xs = [x for x, _ in territory["polygon"]]
        ys = [y for _, y in territory["polygon"]]
        assert all(min(xs) < m["x"] < max(xs) and min(ys) < m["y"] < max(ys) for m in members)
        assert territory["anchor"][1] == min(ys)

    routes = document["routes"]
    assert {tuple(marks[i]["name"] for i in r["step_ids"]) for r in routes} == {
        tuple(pattern["steps"]) for pattern in fixture["expected"]["patterns"]
    }
    assert all(r["is_hypothesis"] and r["event_count"] >= 2 for r in routes)
    # A derived item is never a landmark.
    assert not {r["id"] for r in routes} & set(marks)
    assert all(m["type"] not in ("pattern", "tension", "blind_spot") for m in marks.values())


def test_a_deleted_concept_takes_its_route_off_the_map_at_once(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    build(signed_in, providers)
    before = map_of(signed_in)
    route = before["routes"][0]
    gone = route["step_ids"][0]
    in_territory = [t for t in before["territories"] if gone in t["member_ids"]]
    # The owner's delete, applied as the worker's first step would leave it: the
    # concept is soft-deleted and no analysis job has run again yet.
    with user_session(account[0]) as session:
        node = session.scalars(select(Node).where(Node.id == uuid.UUID(gone))).one()
        node.deleted_at = session.scalar(select(func.now()))
    after = map_of(signed_in)
    assert route["id"] not in {r["id"] for r in after["routes"]}
    assert all(gone not in r["step_ids"] for r in after["routes"])
    assert all(gone not in t["member_ids"] for t in after["territories"])
    for territory in in_territory:
        kept = [t for t in after["territories"] if t["id"] == territory["id"]]
        assert len(territory["member_ids"]) > 3 or not kept
