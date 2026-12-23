"""Framework overlays and the network graph view (M29-T2, T3). Invented data only."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.api.routes import network
from atlas.db.models import Edge, Node, OverlayLabel
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import CORE_TYPES
from atlas.overlays import labels
from tests.support import Builder, build_first_session
from tests.test_live_rows import soft_delete

API = "/api/v1"


def _terms(listed: Any, key: str) -> dict[str, str]:
    framework = next(f for f in listed["frameworks"] if f["key"] == key)
    return {str(t["node_type"]): str(t["term"]) for t in framework["terms"]}


# --- Overlays ---------------------------------------------------------------------


def test_the_frameworks_start_with_their_terms_and_the_vocabulary_is_untouched(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    listed = signed_in.get(f"{API}/overlays").json()
    again = signed_in.get(f"{API}/overlays").json()

    assert listed == again
    assert [f["key"] for f in listed["frameworks"]] == ["cbt", "act", "nvc"]
    assert _terms(listed, "cbt")["belief"] == "Thought or belief"
    assert _terms(listed, "nvc") == {"event": "Observation", "feeling": "Feeling", "need": "Need"}
    with user_session(account[0]) as session:
        rows = session.scalars(select(OverlayLabel)).all()
        assert len(rows) == sum(len(f.terms) for f in labels.FRAMEWORKS)
        # An overlay names kinds of concept; it points at no item.
        assert {row.node_type for row in rows} <= {t.value for t in CORE_TYPES}


def test_the_owner_changes_a_term_adds_one_and_takes_one_out(signed_in: TestClient) -> None:
    signed_in.get(f"{API}/overlays")

    changed = signed_in.put(f"{API}/overlays/cbt/belief", json={"term": "  Automatic   thought "})
    added = signed_in.put(f"{API}/overlays/cbt/need", json={"term": "Core need"})
    removed = signed_in.delete(f"{API}/overlays/cbt/sensation")

    assert (changed.status_code, added.status_code, removed.status_code) == (200, 200, 200)
    terms = _terms(signed_in.get(f"{API}/overlays").json(), "cbt")
    assert terms["belief"] == "Automatic thought" and terms["need"] == "Core need"
    assert "sensation" not in terms
    # What the owner changed is not put back by the starting terms.
    assert _terms(signed_in.get(f"{API}/overlays").json(), "cbt") == terms


def test_a_term_for_a_framework_or_kind_there_is_not_is_refused(signed_in: TestClient) -> None:
    def code(response: object) -> tuple[int, str]:
        return response.status_code, response.json()["error"]["code"]  # type: ignore[attr-defined]

    # The address takes a framework and a kind from fixed lists only.
    assert signed_in.put(f"{API}/overlays/dbt/belief", json={"term": "x"}).status_code == 422
    assert signed_in.put(f"{API}/overlays/cbt/mood", json={"term": "x"}).status_code == 422
    # A pattern is found by the analysis; it is not a core concept and has no overlay.
    assert code(signed_in.put(f"{API}/overlays/cbt/pattern", json={"term": "x"})) == (
        404,
        "type_not_found",
    )
    assert signed_in.put(f"{API}/overlays/cbt/belief", json={"term": ""}).status_code == 422
    assert signed_in.put(f"{API}/overlays/cbt/belief", json={"term": "x" * 61}).status_code == 422
    assert code(signed_in.put(f"{API}/overlays/cbt/belief", json={"term": "   "})) == (
        422,
        "term_invalid",
    )


def test_overlays_are_the_owners_alone(
    client: TestClient, user_id: uuid.UUID, other_user_id: uuid.UUID
) -> None:
    assert client.get(f"{API}/overlays").status_code == 401
    with user_session(user_id) as session:
        labels.ensure(session, user_id)
        labels.put(session, user_id, "cbt", "belief", "Mine")
    with user_session(other_user_id) as session:
        assert session.scalars(select(OverlayLabel)).all() == []
        labels.ensure(session, other_user_id)
        assert labels.listing(session)["cbt"]["belief"] == "Thought or belief"


# --- The network graph ------------------------------------------------------------


def _atlas(user_id: uuid.UUID) -> dict[str, uuid.UUID]:
    with user_session(user_id) as session:
        builder = Builder(session, user_id)
        build_first_session(builder)
        return {name: node.id for name, node in builder.nodes.items()}


def test_the_network_is_the_concepts_and_what_relates_them(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    ids = _atlas(account[0])

    drawn = signed_in.get(f"{API}/network").json()

    assert drawn["total"] == len(drawn["nodes"]) == len(ids)
    names = {node["name"] for node in drawn["nodes"]}
    assert names == set(ids) and "Me" not in names
    by_id = {node["id"]: node for node in drawn["nodes"]}
    related = {
        (edge["type"], by_id[edge["from_id"]]["name"], by_id[edge["to_id"]]["name"])
        for edge in drawn["edges"]
    }
    assert related == {
        ("OCCURRED_IN", "dread", "Review with Dana, January 2026"),
        ("LED_TO", "dread", "going quiet"),
        ("INVOLVES", "Review with Dana, January 2026", "Dana"),
    }
    dread = by_id[str(ids["dread"])]
    assert (dread["type"], dread["life_area"], dread["is_hypothesis"]) == ("feeling", "work", False)
    assert dread["evidence_count"] >= 1


def test_a_hypothesis_is_labelled_and_a_deleted_item_is_not_drawn(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    ids = _atlas(account[0])
    with user_session(account[0]) as session:
        led_to = session.scalars(select(Edge).where(Edge.type == "LED_TO")).one()
        led_to.status = "hypothesis"
        session.flush()
        soft_delete(session, Node, {ids["Dana"]})

    drawn = signed_in.get(f"{API}/network").json()

    assert "Dana" not in {node["name"] for node in drawn["nodes"]}
    # The relationship to the deleted concept went with it.
    assert {edge["type"] for edge in drawn["edges"]} == {"OCCURRED_IN", "LED_TO"}
    guess = next(edge for edge in drawn["edges"] if edge["type"] == "LED_TO")
    assert guess["is_hypothesis"] is True and guess["status_line"]


def test_a_large_atlas_is_cut_to_what_has_most_behind_it(
    signed_in: TestClient, account: tuple[uuid.UUID, str], monkeypatch: object
) -> None:
    ids = _atlas(account[0])
    monkeypatch.setattr(network, "MAX_NODES", 2)  # type: ignore[attr-defined]

    drawn = signed_in.get(f"{API}/network").json()

    assert (len(drawn["nodes"]), drawn["total"]) == (2, len(ids))
    kept = {node["id"] for node in drawn["nodes"]}
    assert all(edge["from_id"] in kept and edge["to_id"] in kept for edge in drawn["edges"])
    counts = [node["evidence_count"] for node in drawn["nodes"]]
    assert counts == sorted(counts, reverse=True)


def test_the_network_needs_a_signed_in_owner(client: TestClient) -> None:
    assert client.get(f"{API}/network").status_code == 401


def test_the_frameworks_in_the_address_are_the_frameworks_there_are() -> None:
    from typing import get_args

    from atlas.api.routes.overlays import FrameworkKey

    assert set(get_args(FrameworkKey)) == set(labels.BY_KEY)
