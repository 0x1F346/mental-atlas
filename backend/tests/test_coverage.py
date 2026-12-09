"""Coverage measures over the graph (M15-T1, plan v2 section 8.5). Invented data only."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, update

from atlas.db.models import Node
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import CORE_TYPES, LifeArea
from atlas.graph import coverage
from atlas.graph.coverage import AREAS, AROUND, GROUP_OF, GROUPS, INNER, Cell
from atlas.graph.light import region_light
from atlas.graph.store import GraphNode, load_graph
from atlas.providers.base import Providers
from tests.test_item_edits import API, committed, done, landmark


def concept(
    name: str,
    node_type: str,
    area: str | None,
    quotes: int = 1,
    *,
    status: str = "stated",
    also_in: tuple[str, ...] = (),
    is_self: bool = False,
) -> GraphNode:
    return GraphNode(
        id=uuid.uuid4(),
        type=node_type,
        kind=None,
        name=name,
        normalized_name=name,
        description=None,
        attributes={"is_self": True} if is_self else {},
        status=status,
        noticed_by=("self",),
        evidence_count=quotes,
        first_seen_at=None,
        last_seen_at=None,
        life_area=area,
        life_area_weights={},
        is_system=is_self,
        also_in=also_in,
    )


def test_every_core_type_is_in_exactly_one_group() -> None:
    assert set(GROUP_OF) == {t.value for t in CORE_TYPES}
    assert not set(GROUPS[AROUND]) & set(GROUPS[INNER])
    assert tuple(a.value for a in LifeArea) == AREAS


def test_an_empty_atlas_has_every_area_and_nothing_in_any() -> None:
    measured = coverage.measure_nodes([])
    assert list(measured.areas) == list(AREAS)
    for area in measured.areas.values():
        assert (area.concepts, area.quotes, area.guesses, area.light) == (0, 0, 0, 0.0)
        assert area.of_group(AROUND) == Cell() == area.of_group(INNER)
    # With nothing to tell them apart, the vocabulary's own order decides.
    assert [a.area for a in measured.thinnest()] == list(AREAS)


def test_concepts_and_quotes_are_counted_by_area_type_and_group() -> None:
    measured = coverage.measure_nodes(
        [
            concept("Dana", "person", "work", 3),
            concept("the review", "event", "work", 2),
            concept("dread", "feeling", "work", 4),
            concept("my father", "person", "family", 1),
            # No area of its own: it is drawn in Self, as on the map.
            concept("walking", "behaviour", None, 2),
        ]
    )
    work = measured.area("work")
    assert (work.concepts, work.quotes) == (3, 9)
    assert work.of_type("person") == Cell(1, 3) and work.of_type("belief") == Cell()
    assert work.of_group(AROUND) == Cell(2, 5) and work.of_group(INNER) == Cell(1, 4)
    assert work.light == region_light(9)
    assert measured.area("family").of_group(INNER) == Cell()
    assert measured.area("self").of_type("behaviour") == Cell(1, 2)
    assert [a.area for a in measured.thinnest()] == [
        "love", "friendships", "body_health", "family", "self", "work",
    ]  # fmt: skip


def test_a_guess_is_not_something_known() -> None:
    measured = coverage.measure_nodes(
        [
            concept("shame", "feeling", "family", 5, status="hypothesis"),
            concept("my father", "person", "family", 1),
        ]
    )
    family = measured.area("family")
    assert (family.concepts, family.quotes, family.guesses) == (1, 1, 1)
    assert family.of_group(INNER) == Cell()


def test_a_concept_counts_in_every_area_the_owner_put_it_in_and_the_owner_in_none() -> None:
    measured = coverage.measure_nodes(
        [
            concept("my sister", "person", "family", 2, also_in=("friendships", "family")),
            concept("Me", "person", "self", 40, is_self=True),
            # Not a concept on the map: derived and unsorted types are left out.
            concept("a pattern", "pattern", "work", 9),
            concept("loose end", "unsorted", "work", 9),
        ]
    )
    assert measured.area("family").quotes == 2 == measured.area("friendships").quotes
    assert measured.area("self").concepts == 0 and measured.area("work").concepts == 0


def test_ties_in_quotes_are_broken_by_concepts_then_by_the_vocabulary_order() -> None:
    measured = coverage.measure_nodes(
        [
            concept("a", "person", "work", 2),
            concept("b", "person", "family", 1),
            concept("c", "event", "family", 1),
        ]
    )
    order = [a.area for a in measured.thinnest()]
    assert order.index("work") < order.index("family")
    assert order[:4] == ["love", "friendships", "body_health", "self"]


# --- Against a committed fixture ------------------------------------------------


def test_coverage_of_the_fixture_matches_what_the_map_lights(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    with user_session(account[0]) as session:
        measured = coverage.measure(load_graph(session))
    lights = {r["key"]: r["light"] for r in signed_in.get(f"{API}/map").json()["regions"]}
    # The owner's own concept is in no count here, and the fixture gives it no quote.
    assert {key: area.light for key, area in measured.areas.items()} == lights
    assert measured.area("love").concepts == 0 == measured.area("friendships").concepts
    assert measured.area("work").of_group(INNER).concepts >= 2
    # The fixture's guess (shame, in Family) is counted apart.
    assert measured.area("family").guesses == 1
    assert [a.area for a in measured.thinnest()][:2] == ["love", "friendships"]
    assert measured.thinnest()[-1].area == "work"


def test_a_deleted_concept_is_in_no_count_and_a_restore_brings_it_back(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    dread = landmark(signed_in, "dread")

    def work() -> coverage.AreaCoverage:
        with user_session(account[0]) as session:
            return coverage.measure(load_graph(session)).area("work")

    before = work()
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{dread['id']}"))
    after = work()
    assert after.concepts == before.concepts - 1
    assert after.quotes == before.quotes - dread["evidence_count"]
    assert after.of_type("feeling").concepts == before.of_type("feeling").concepts - 1
    done(signed_in, providers, signed_in.post(f"{API}/nodes/{dread['id']}/restore"))
    assert work() == before


def test_coverage_reads_no_date(account: tuple[uuid.UUID, str], providers: Providers) -> None:
    """Moving every date changes nothing: coverage cannot show when or how often."""
    committed(providers, account[0])
    with user_session(account[0]) as session:
        before = coverage.measure(load_graph(session))
        assert before.area("work").concepts > 0
        changed = session.begin_nested()
        session.execute(update(Node).values(first_seen_at=func.now(), last_seen_at=func.now()))
        session.expire_all()
        assert coverage.measure(load_graph(session)) == before
        changed.rollback()
