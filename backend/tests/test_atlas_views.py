"""Atlas views (M18): what the analysis jobs found, on the map and in its lists.
Invented data only."""

import datetime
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
from tests.support import Builder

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


def test_a_pattern_card_is_backed_by_two_sources_and_opens_to_its_quotes(
    signed_in: TestClient, providers: Providers
) -> None:
    """The milestone's done-when."""
    fixture = build(signed_in, providers)
    cards = signed_in.get(f"{API}/patterns").json()
    assert {tuple(s["name"] for s in card["steps"]) for card in cards} == {
        tuple(pattern["steps"]) for pattern in fixture["expected"]["patterns"]
    }
    for card in cards:
        assert card["is_hypothesis"] and card["status_line"].startswith("Hypothesis")
        assert card["event_count"] >= 2 and card["source_count"] >= 2 and card["found_at"]
        detail = signed_in.get(f"{API}/patterns/{card['id']}").json()
        assert [s["id"] for s in detail["steps"]] == [s["id"] for s in card["steps"]]
        expected = next(
            p for p in fixture["expected"]["patterns"]
            if p["steps"] == [s["name"] for s in card["steps"]]
        )  # fmt: skip
        assert sorted(e["event"]["name"] for e in detail["events"]) == sorted(expected["events"])
        # Every event opens to quotes, and between them they come from two sources or more.
        assert all(event["quotes"] for event in detail["events"])
        quotes = [quote for event in detail["events"] for quote in event["quotes"]]
        assert all(q["quote"] and q["source_title"] and q["segment_id"] for q in quotes)
        assert len({q["source_id"] for q in quotes}) == card["source_count"] >= 2
        for event in detail["events"]:
            assert len({q["id"] for q in event["quotes"]}) == len(event["quotes"])
    assert signed_in.get(f"{API}/patterns/{uuid.uuid4()}").status_code == 404


def test_tensions_and_blind_spots_are_listed_and_marked_with_their_labels(
    signed_in: TestClient, providers: Providers
) -> None:
    fixture = build(signed_in, providers)
    tensions = signed_in.get(f"{API}/tensions").json()
    assert {tuple(sorted(s["name"] for s in t["sides"])) for t in tensions} == {
        tuple(sorted(sides)) for sides in fixture["expected"]["tensions"]
    }
    # A derived item is a hypothesis or an observation, never stated, and says which.
    assert all(t["status"] in ("hypothesis", "observed") for t in tensions)
    assert all(t["status_line"].lower().startswith(t["status"]) for t in tensions)
    two_sided = [t for t in tensions if len(t["sides"]) == 2]
    assert two_sided and all(t["edge_id"] for t in two_sided)
    assert all(t["edge_id"] is None for t in tensions if len(t["sides"]) == 1)
    # The relationship opens to quotes.
    opened = signed_in.get(f"{API}/edges/{two_sided[0]['edge_id']}/evidence").json()
    assert opened["items"]

    spots = signed_in.get(f"{API}/blind-spots").json()
    assert sorted(s["concept"]["name"] for s in spots) == sorted(fixture["expected"]["blind_spots"])
    assert all(s["status"] == s["concept"]["status"] != "stated" for s in spots)
    assert all(s["source_count"] >= 2 for s in spots)

    document = map_of(signed_in)
    marks = {mark["id"]: mark for mark in document["landmarks"]}
    markers = {marker["id"]: marker for marker in document["markers"]}
    assert set(markers) == {t["id"] for t in tensions} | {s["id"] for s in spots}
    for spot in spots:
        marker = markers[spot["id"]]
        concept = marks[spot["concept"]["id"]]
        assert marker["kind"] == "blind_spot" and marker["node_ids"] == [concept["id"]]
        assert (marker["x"], marker["y"]) == (round(concept["x"], 2), round(concept["y"], 2))
        assert marker["status_line"] == spot["status_line"]
    for tension in two_sided:
        marker = markers[tension["id"]]
        first, second = (marks[i] for i in marker["node_ids"])
        assert marker["kind"] == "tension"
        assert marker["x"] == round((first["x"] + second["x"]) / 2, 2)


def test_an_empty_atlas_has_no_derived_items(signed_in: TestClient) -> None:
    for path in ("patterns", "tensions", "blind-spots"):
        assert signed_in.get(f"{API}/{path}").json() == []


def test_the_unsorted_tray_groups_misfits_by_suggested_type(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    when = datetime.datetime(2026, 1, 5, 9, tzinfo=datetime.UTC)
    with user_session(account[0]) as session:
        builder = Builder(session, account[0])
        one = builder.source("Invented session one", when)
        two = builder.source("Invented session two", when + datetime.timedelta(days=7))
        misfits = [
            ("the allotment", "Place", "No type for a place."),
            ("the old flat", "place", "No type for a place."),
            ("Sunday roast", "Ritual", "A habit shared by a group."),
            ("worry", "Feeling", "Failed validation: invalid_attributes"),
            ("the thing", "", ""),
        ]
        for name, suggested, reason in misfits:
            node = one.node("unsorted", name)
            node.attributes = {"suggested_type": suggested, "reason": reason}
            one.link(one.say("self", f"Invented line about {name}."), node)
        two.link(
            two.say("self", "Invented line about the allotment again."),
            builder.nodes["the allotment"],
        )
        one.link(one.say("self", "Invented line about dread."), one.node("feeling", "dread"))
        one.commit()
        gone = builder.nodes["the old flat"].id
        allotment = builder.nodes["the allotment"].id

    groups = signed_in.get(f"{API}/unsorted").json()
    # The largest group first; what was given no type last. Wording differs only in case.
    assert [(g["suggested_type"], [i["name"] for i in g["items"]]) for g in groups] == [
        ("Place", ["the allotment", "the old flat"]),
        ("Feeling", ["worry"]),
        ("Ritual", ["Sunday roast"]),
        ("", ["the thing"]),
    ]
    # A suggestion the vocabulary already has is marked: nothing is lacking there.
    assert [g["known_type"] for g in groups] == [None, "feeling", None, None]
    first = groups[0]["items"][0]
    assert (first["reason"], first["evidence_count"], first["source_count"]) == (
        "No type for a place.", 2, 2,
    )  # fmt: skip

    # Each opens to its quotes, and nothing else does through this door.
    quotes = signed_in.get(f"{API}/unsorted/{allotment}/evidence").json()
    assert [q["quote"] for q in quotes["items"]] == [
        "Invented line about the allotment.",
        "Invented line about the allotment again.",
    ]
    assert signed_in.get(f"{API}/unsorted/{uuid.uuid4()}/evidence").status_code == 404
    # Unsorted items are kept off the map, which only counts them.
    document = map_of(signed_in)
    assert document["unsorted_count"] == 5
    assert all(mark["type"] != "unsorted" for mark in document["landmarks"])

    # A soft-deleted misfit leaves the tray and the count (rule 19).
    with user_session(account[0]) as session:
        node = session.scalars(select(Node).where(Node.id == gone)).one()
        node.deleted_at = session.scalar(select(func.now()))
    groups = signed_in.get(f"{API}/unsorted").json()
    assert [i["name"] for i in groups[0]["items"]] != ["the allotment", "the old flat"]
    assert "the old flat" not in [i["name"] for g in groups for i in g["items"]]
    assert map_of(signed_in)["unsorted_count"] == 4
    assert signed_in.get(f"{API}/unsorted/{gone}/evidence").status_code == 404
