import math

import pytest

from atlas.domain.generated.vocabulary import LifeArea
from atlas.graph.geometry import CENTRE, WEDGES, Geometry
from atlas.graph.layout import (
    BANDS,
    CORE,
    MIDDLE,
    MIN_DISTANCE,
    RIM,
    TIGHTEST,
    ToPlace,
    band_for,
    band_range,
    in_band,
    inside,
    place,
    spacing,
    trade_places,
)

AREAS = [*WEDGES, LifeArea.SELF]


def items(count: int, area: LifeArea, prefix: str = "n", **more: object) -> list[ToPlace]:
    return [ToPlace(f"{prefix}{i}", f"feeling:{prefix}{i}", area, **more) for i in range(count)]  # type: ignore[arg-type]


def min_gap(points: list[tuple[float, float]]) -> float:
    return min(math.dist(a, b) for i, a in enumerate(points) for b in points[i + 1 :])


def test_regions_tile_the_disc_in_clockwise_order_from_the_top() -> None:
    geometry = Geometry(7)
    assert geometry.region_of(CENTRE) is LifeArea.SELF
    for index, area in enumerate(WEDGES):
        assert geometry.region_of(geometry.cartesian(320, index * 72 + 36)) is area
        assert geometry.region_of(geometry.anchor(area)) is area
    assert geometry.region_of((500, 180)) is LifeArea.LOVE  # Just right of the top.
    assert geometry.region_of((5, 5)) is None
    # Every point on the disc belongs to exactly one region.
    for radius in range(0, 440, 20):
        for angle in range(0, 360, 5):
            assert geometry.region_of(geometry.cartesian(radius, angle)) in AREAS


def test_borders_are_seeded_and_never_change() -> None:
    first, again, other = Geometry(42), Geometry(42), Geometry(43)
    assert first.parameters() == again.parameters()
    assert first.polygon(LifeArea.WORK) != other.polygon(LifeArea.WORK)
    work = first.parameters()["regions"]["work"]
    assert len(work["polygon"]) > 40 and set(first.parameters()["regions"]) == {
        a.value for a in AREAS
    }
    # Coastlines are roughened, not circular.
    radii = {round(first.outer_radius(a)) for a in range(0, 360, 10)}
    assert len(radii) > 5


def test_polygon_vertices_lie_on_the_regions_edge() -> None:
    geometry = Geometry(3)
    ring = [(10 * math.cos(math.tau * k / 12), 10 * math.sin(math.tau * k / 12)) for k in range(12)]
    for area in AREAS:
        for x, y in geometry.polygon(area):
            around = {geometry.region_of((x + dx, y + dy)) for dx, dy in ring}
            # An edge vertex has the region on one side and something else on the other.
            assert area in around and len(around) > 1, (area, x, y)


@pytest.mark.parametrize("area", AREAS)
def test_every_concept_sits_inside_its_home_region_without_overlap(area: LifeArea) -> None:
    geometry = Geometry(11)
    positions = place(geometry, {}, items(40, area))
    assert len(positions) == 40
    assert all(inside(geometry, point, area) for point in positions.values())
    assert min_gap(list(positions.values())) >= spacing(geometry, area, 40) - 0.01


@pytest.mark.parametrize("area", [LifeArea.SELF, LifeArea.LOVE])
@pytest.mark.parametrize("count", [82, 150])
def test_a_crowded_region_packs_closer_and_never_overlaps(area: LifeArea, count: int) -> None:
    geometry = Geometry(11)
    gap = spacing(geometry, area, count)
    assert gap < MIN_DISTANCE and spacing(geometry, area, 10) == MIN_DISTANCE
    for band in (None, RIM):
        positions = place(geometry, {}, items(count, area, band=band))
        assert all(inside(geometry, point, area) for point in positions.values())
        assert min_gap(list(positions.values())) >= gap - 0.01


def test_a_region_past_a_few_hundred_landmarks_still_never_overlaps() -> None:
    """M18-T4. At the old floor of 14 units a region was full at about 250 landmarks."""
    geometry, area, count = Geometry(11), LifeArea.SELF, 420
    gap = spacing(geometry, area, count)
    assert TIGHTEST < gap < 14.0
    positions = place(geometry, {}, items(count, area))
    assert len(set(positions.values())) == count
    assert all(inside(geometry, point, area) for point in positions.values())
    assert min_gap(list(positions.values())) >= gap - 0.01
    # A region that is not that full is spaced exactly as before.
    assert spacing(geometry, area, 150) > 14.0 and spacing(geometry, area, 10) == MIN_DISTANCE


def test_placement_is_deterministic() -> None:
    geometry = Geometry(11)
    new = items(15, LifeArea.WORK) + items(10, LifeArea.FAMILY, "f")
    assert place(geometry, {}, new) == place(Geometry(11), {}, list(reversed(new)))
    assert place(geometry, {}, new) != place(Geometry(12), {}, new)


def test_existing_landmarks_are_pinned() -> None:
    geometry = Geometry(11)
    first = place(geometry, {}, items(20, LifeArea.WORK))
    second = place(geometry, first, items(20, LifeArea.WORK, "m"))
    assert set(second) == {f"m{i}" for i in range(20)}  # Only new positions are returned.
    everything = [*first.values(), *second.values()]
    assert min_gap(everything) >= MIN_DISTANCE - 0.01
    # The same concept placed later, alone, lands where it did the first time.
    alone = place(geometry, {}, items(1, LifeArea.WORK))
    assert alone["n0"] == place(geometry, {}, items(1, LifeArea.WORK))["n0"]


def test_a_concept_is_placed_near_its_neighbours() -> None:
    geometry = Geometry(11)
    base = place(geometry, {}, items(3, LifeArea.WORK))
    linked = ToPlace("x", "belief:x", LifeArea.WORK, neighbours=["n0", "n1", "n2"])
    stranger = ToPlace("y", "belief:y", LifeArea.WORK)
    placed = place(geometry, base, [linked, stranger])
    centre = (sum(p[0] for p in base.values()) / 3, sum(p[1] for p in base.values()) / 3)
    assert math.dist(placed["x"], centre) < 120
    assert inside(geometry, placed["x"], LifeArea.WORK)


def test_a_second_life_area_pulls_a_concept_towards_its_border() -> None:
    geometry = Geometry(11)
    plain = ToPlace("a", "feeling:same", LifeArea.WORK, weights={"work": 1.0})
    pulled = ToPlace("a", "feeling:same", LifeArea.WORK, weights={"work": 0.6, "family": 0.4})
    weak = ToPlace("a", "feeling:same", LifeArea.WORK, weights={"work": 0.8, "family": 0.2})
    family = geometry.anchor(LifeArea.FAMILY)
    at_plain = place(geometry, {}, [plain])["a"]
    at_pulled = place(geometry, {}, [pulled])["a"]
    assert math.dist(at_pulled, family) < math.dist(at_plain, family)
    assert inside(geometry, at_pulled, LifeArea.WORK)
    assert place(geometry, {}, [weak])["a"] == at_plain


def test_the_owner_sits_at_the_centre_of_self() -> None:
    geometry = Geometry(11)
    me = ToPlace("me", "person:me", LifeArea.SELF, is_self=True)
    positions = place(geometry, {}, [me, *items(12, LifeArea.SELF)])
    assert positions["me"] == CENTRE
    others = [p for key, p in positions.items() if key != "me"]
    assert all(math.dist(p, CENTRE) >= MIN_DISTANCE - 0.01 for p in others)


def test_the_band_follows_the_number_of_sources() -> None:
    assert [band_for(n) for n in (0, 1, 2, 3, 7)] == [RIM, RIM, MIDDLE, CORE, CORE]
    for area in AREAS:
        ranges = [band_range(area, band) for band in BANDS]
        # Core is nearest the centre of the map; the bands meet and do not overlap.
        assert ranges[0][0] < ranges[0][1] == ranges[1][0] < ranges[1][1] == ranges[2][0]


@pytest.mark.parametrize("area", AREAS)
@pytest.mark.parametrize("band", BANDS)
def test_a_concept_sits_inside_its_band(area: LifeArea, band: int) -> None:
    geometry = Geometry(11)
    positions = place(geometry, {}, items(4, area, band=band))
    assert all(inside(geometry, point, area) for point in positions.values())
    assert all(in_band(point, area, band) for point in positions.values())
    assert min_gap(list(positions.values())) >= MIN_DISTANCE - 0.01


def test_what_recurs_sits_nearer_the_centre() -> None:
    geometry = Geometry(11)
    new = [
        *items(5, LifeArea.WORK, "c", band=CORE),
        *items(5, LifeArea.WORK, "m", band=MIDDLE),
        *items(5, LifeArea.WORK, "r", band=RIM),
    ]
    positions = place(geometry, {}, new)

    def furthest(prefix: str) -> float:
        return max(math.dist(p, CENTRE) for key, p in positions.items() if key[0] == prefix)

    def nearest(prefix: str) -> float:
        return min(math.dist(p, CENTRE) for key, p in positions.items() if key[0] == prefix)

    assert furthest("c") <= nearest("m") + 0.02 and furthest("m") <= nearest("r") + 0.02


def test_a_full_band_spills_into_the_rest_of_the_region() -> None:
    geometry = Geometry(11)
    positions = place(geometry, {}, items(60, LifeArea.WORK, band=CORE))
    points = list(positions.values())
    assert all(inside(geometry, point, LifeArea.WORK) for point in points)
    assert min_gap(points) >= spacing(geometry, LifeArea.WORK, 60) - 0.01
    assert any(not in_band(point, LifeArea.WORK, CORE) for point in points)
    assert sum(in_band(point, LifeArea.WORK, CORE) for point in points) >= 10


def test_a_concept_that_changes_band_trades_places_with_one_that_spilled_there() -> None:
    # One source so far: everything belongs on the rim, and what does not fit has spilled
    # into the other bands. A concept then seen in three sources belongs in the core.
    geometry = Geometry(7)
    area = LifeArea.WORK
    first = items(60, area, band=RIM)
    positions = place(geometry, {}, first)
    spilled_into_core = [i for i, point in positions.items() if in_band(point, area, CORE)]
    assert spilled_into_core
    movers = [i for i, point in positions.items() if in_band(point, area, RIM)][:5]
    bands = {item.id: (CORE if item.id in movers else RIM) for item in first}
    homes = {item.id: area for item in first}

    traded = trade_places(geometry, positions, homes, bands, movers)

    after = {**positions, **traded}
    assert all(in_band(after[i], area, CORE) for i in movers)
    # Places were exchanged: the same spots are in use, so nothing overlaps that did not.
    assert sorted(after.values()) == sorted(positions.values())
    changed = {i for i in positions if after[i] != positions[i]}
    assert len(changed) == 2 * len(movers)
    # The ones that made way were on the wrong band and are now on their own.
    assert all(in_band(after[i], area, RIM) for i in changed - set(movers))


def test_a_concept_with_no_one_to_trade_with_is_left_for_placing() -> None:
    geometry = Geometry(7)
    area = LifeArea.WORK
    first = items(4, area, band=RIM)
    positions = place(geometry, {}, first)
    bands = {item.id: RIM for item in first} | {"n0": CORE}
    homes = {item.id: area for item in first}
    assert trade_places(geometry, positions, homes, bands, ["n0"]) == {}
