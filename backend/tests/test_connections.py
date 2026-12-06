"""M6F-T10: what connects two concepts. An invented graph, built in memory."""

import uuid

from fastapi.testclient import TestClient

from atlas.graph.store import MAX_PATHS, GraphEdge, GraphNode, InMemoryGraphStore
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_sources_api import API, create_text


def node(name: str, node_type: str = "feeling", *, is_self: bool = False) -> GraphNode:
    return GraphNode(
        id=uuid.uuid5(uuid.NAMESPACE_DNS, name),
        type=node_type,
        kind=None,
        name=name,
        normalized_name=name,
        description=None,
        attributes={"is_self": True} if is_self else {},
        status="stated",
        noticed_by=("self",),
        evidence_count=1,
        first_seen_at=None,
        last_seen_at=None,
        life_area=None,
        life_area_weights={},
        is_system=is_self,
    )


def edge(start: GraphNode, end: GraphNode, edge_type: str = "LED_TO") -> GraphEdge:
    return GraphEdge(
        id=uuid.uuid5(uuid.NAMESPACE_DNS, f"{start.name}>{edge_type}>{end.name}"),
        type=edge_type,
        from_id=start.id,
        to_id=end.id,
        context_event_id=None,
        attributes={},
        status="stated",
        noticed_by=("self",),
        evidence_count=1,
        first_seen_at=None,
        last_seen_at=None,
        valid_from=None,
        valid_to=None,
    )


ME = node("Me", "person", is_self=True)
ANA = node("Ana", "person")
BEA = node("Bea", "person")
DREAD = node("dread")
QUIET = node("going quiet", "behaviour")
SAFETY = node("safety", "need")
FAR = node("far away")
ALONE = node("alone")


def graph(*edges: GraphEdge) -> InMemoryGraphStore:
    return InMemoryGraphStore([ME, ANA, BEA, DREAD, QUIET, SAFETY, FAR, ALONE], list(edges))


def names(nodes: tuple[GraphNode, ...]) -> list[str]:
    return [item.name for item in nodes]


def test_a_shared_neighbour_connects_two_people_in_either_direction() -> None:
    store = graph(edge(DREAD, ANA, "ABOUT"), edge(DREAD, BEA, "ABOUT"))
    found = store.connections(ANA.id, BEA.id)
    assert names(found.nodes) == ["dread"]
    assert len(found.edges) == 2
    assert names(store.connections(BEA.id, ANA.id).nodes) == ["dread"]


def test_paths_longer_than_three_relationships_are_left_out() -> None:
    chain = [edge(ANA, DREAD), edge(DREAD, QUIET), edge(QUIET, SAFETY), edge(SAFETY, BEA)]
    assert graph(*chain).connections(ANA.id, BEA.id).nodes == ()
    shorter = graph(edge(ANA, DREAD), edge(DREAD, QUIET), edge(QUIET, BEA))
    found = shorter.connections(ANA.id, BEA.id)
    assert names(found.nodes) == ["dread", "going quiet"]
    assert len(found.edges) == 3


def test_the_owner_is_never_a_step_on_the_way() -> None:
    store = graph(edge(ME, ANA, "HAS"), edge(ME, BEA, "HAS"))
    assert store.connections(ANA.id, BEA.id).nodes == ()
    # The owner can still be one of the two ends.
    direct = store.connections(ME.id, ANA.id)
    assert direct.nodes == () and len(direct.edges) == 1


def test_a_direct_relationship_and_a_longer_way_are_both_returned() -> None:
    store = graph(
        edge(ANA, BEA, "CONFLICTS_WITH"), edge(DREAD, ANA, "ABOUT"), edge(DREAD, BEA, "ABOUT")
    )
    found = store.connections(ANA.id, BEA.id)
    assert names(found.nodes) == ["dread"]
    assert sorted(item.type for item in found.edges) == ["ABOUT", "ABOUT", "CONFLICTS_WITH"]


def test_dead_ends_and_unknown_or_equal_ends_give_nothing() -> None:
    store = graph(edge(DREAD, ANA, "ABOUT"), edge(DREAD, BEA, "ABOUT"), edge(DREAD, FAR))
    assert "far away" not in names(store.connections(ANA.id, BEA.id).nodes)
    assert store.connections(ANA.id, ALONE.id).edges == ()
    assert store.connections(ANA.id, ANA.id).edges == ()
    assert store.connections(ANA.id, uuid.uuid4()).edges == ()


def test_a_very_dense_graph_is_cut_off_and_says_so() -> None:
    middles = [node(f"middle {index}") for index in range(MAX_PATHS + 5)]
    edges = [edge(ANA, middle) for middle in middles] + [edge(middle, BEA) for middle in middles]
    found = InMemoryGraphStore([ANA, BEA, *middles], edges).connections(ANA.id, BEA.id)
    assert found.truncated
    assert len(found.nodes) == MAX_PATHS


def test_the_route_answers_for_two_landmarks_and_refuses_bad_pairs(
    signed_in: TestClient, providers: Providers
) -> None:
    create_text(signed_in)
    run_pipeline(providers)
    landmarks = signed_in.get(f"{API}/map").json()["landmarks"]
    me = next(item for item in landmarks if item["is_self"])
    other = next(item for item in landmarks if not item["is_self"])
    params = {"first": me["id"], "second": other["id"]}
    body = signed_in.get(f"{API}/connections", params=params).json()
    assert body["first"]["id"] == me["id"] and body["second"]["id"] == other["id"]
    assert body["max_hops"] == 3 and body["truncated"] is False
    assert isinstance(body["between"], list) and isinstance(body["edges"], list)
    same = signed_in.get(f"{API}/connections", params={"first": me["id"], "second": me["id"]})
    assert same.status_code == 422
    missing = {"first": me["id"], "second": str(uuid.uuid4())}
    assert signed_in.get(f"{API}/connections", params=missing).status_code == 404
