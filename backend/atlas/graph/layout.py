"""Placing concepts on the map.

A concept keeps its position once placed. Placement is deterministic: the same
inputs and seed give the same positions, on every device, because it runs in the
worker and the result is stored.
"""

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache

from atlas.domain.generated.vocabulary import LifeArea
from atlas.graph.geometry import CENTRE, INNER_RADIUS, OUTER_RADIUS, Geometry, Point

MIN_DISTANCE = 36.0  # No two landmarks sit closer than this while their region has room.
# A crowded region packs closer, down to this. At 14 a region held 250 to 350 landmarks
# and the next one landed on top of another; at 6 it holds 1,400 to 1,900, and the map
# lets the owner zoom in far enough to tell them apart (M18-T4).
TIGHTEST = 6.0
PACKING = 1.3  # Region area one landmark needs, in squares of its spacing.
BAND_PACKING = 1.7  # The same inside one band, which is a thin strip and packs less well.
BORDER_PULL_WEIGHT = 0.3  # A second area holding this much weight pulls the landmark.
BORDER_PULL = 0.6  # How far towards that border, as a share of the way.
RELAX_ROUNDS = 120
MARGIN = 24.0  # Keep landmarks this far inside their region.

# Three bands per region, by how many sources a concept appears in. What recurs sits
# nearer the centre of the map; what was seen once sits at the rim.
CORE, MIDDLE, RIM = 0, 1, 2
BANDS = (CORE, MIDDLE, RIM)
# The radii a landmark can use, clear of the roughened edges and the margin.
_WEDGE_SPAN = (INNER_RADIUS + 30.0, OUTER_RADIUS - 35.0)
_SELF_SPAN = (MIN_DISTANCE, INNER_RADIUS - 30.0)


def band_for(sources: int) -> int:
    """The band for a concept that appears in this many sources."""
    if sources >= 3:
        return CORE
    return MIDDLE if sources == 2 else RIM


def band_range(area: LifeArea, band: int) -> tuple[float, float]:
    """The band's radii from the centre of the map: a third of the region's depth."""
    low, high = _SELF_SPAN if area is LifeArea.SELF else _WEDGE_SPAN
    step = (high - low) / len(BANDS)
    return low + band * step, low + (band + 1) * step


def in_band(point: Point, area: LifeArea, band: int | None) -> bool:
    if band is None:
        return True
    low, high = band_range(area, band)
    return low - 0.01 <= math.dist(point, CENTRE) <= high + 0.01


@dataclass(frozen=True)
class ToPlace:
    """A concept that needs a position."""

    id: str
    key: str  # Stable across reprocessing: type and normalised name.
    home: LifeArea
    weights: Mapping[str, float] = field(default_factory=dict)
    neighbours: Sequence[str] = ()
    is_self: bool = False
    band: int | None = None  # None: anywhere in the region.


def _rng(seed: int, key: str) -> random.Random:
    return random.Random(f"{seed}:{key}")


def inside(geometry: Geometry, point: Point, area: LifeArea) -> bool:
    """Whether a point lies in the region with a margin all round."""
    if geometry.region_of(point) is not area:
        return False
    return all(
        geometry.region_of((point[0] + dx, point[1] + dy)) is area
        for dx, dy in ((MARGIN, 0.0), (-MARGIN, 0.0), (0.0, MARGIN), (0.0, -MARGIN))
    )


_GRID = 10.0


@lru_cache(maxsize=64)
def _usable_areas(seed: int) -> dict[tuple[LifeArea, int | None], float]:
    """The area a landmark can sit in, counted on a grid: per region (band None) and per band."""
    geometry = Geometry(seed)
    areas: dict[tuple[LifeArea, int | None], float] = {}
    steps = int(1000 / _GRID)
    for i in range(steps):
        for j in range(steps):
            point = ((i + 0.5) * _GRID, (j + 0.5) * _GRID)
            area = geometry.region_of(point)
            if area is None or not inside(geometry, point, area):
                continue
            areas[area, None] = areas.get((area, None), 0.0) + _GRID * _GRID
            band = band_of(point, area)
            if band is not None:
                areas[area, band] = areas.get((area, band), 0.0) + _GRID * _GRID
    return areas


def band_of(point: Point, area: LifeArea) -> int | None:
    """The band a point lies in, or None when it is outside all three."""
    return next((band for band in BANDS if in_band(point, area, band)), None)


def spacing(geometry: Geometry, area: LifeArea, count: int) -> float:
    """How far apart landmarks sit in a region holding `count` of them."""
    if count <= 0:
        return MIN_DISTANCE
    room = _usable_areas(geometry.seed).get((area, None), 0.0)
    return max(TIGHTEST, min(MIN_DISTANCE, math.sqrt(room / (PACKING * count))))


def random_point(
    geometry: Geometry, area: LifeArea, rng: random.Random, band: int | None = None
) -> Point:
    """A seeded random point inside the region, and inside the band when one is given."""
    low, high = (0.0, 500.0) if band is None else band_range(area, band)
    for _ in range(400):
        radius = math.sqrt(low * low + rng.random() * (high * high - low * low))
        candidate = geometry.cartesian(radius, rng.uniform(0.0, 360.0))
        if inside(geometry, candidate, area):
            return candidate
    return geometry.anchor(area) if band is None else random_point(geometry, area, rng)


def pull_into(geometry: Geometry, point: Point, area: LifeArea) -> Point:
    """Move a point towards the region's centre until it is inside the region."""
    if inside(geometry, point, area):
        return point
    anchor = geometry.anchor(area)
    for step in range(1, 41):
        share = step / 40
        candidate = (
            point[0] + (anchor[0] - point[0]) * share,
            point[1] + (anchor[1] - point[1]) * share,
        )
        if inside(geometry, candidate, area):
            return candidate
    return anchor


def into_band(geometry: Geometry, point: Point, area: LifeArea, band: int | None) -> Point:
    """Move a point into the band and inside the region, and keep it in the band.

    The radius is brought into the band along the point's own direction. If that
    leaves the point too near a side border, it slides round the band towards the
    region's middle. It is not pulled towards the region's centre point: that point
    lies in the middle band, so a rim or core landmark near a border would leave its
    band by a few units, and a later trade of places would take it for one that had.
    """
    if band is None:
        return pull_into(geometry, point, area)
    low, high = band_range(area, band)
    radius, angle = geometry.polar(point)
    if not in_band(point, area, band):
        radius = min(max(radius, low), high)
        point = geometry.cartesian(radius, angle)
    if inside(geometry, point, area):
        return point
    middle = (low + high) / 2
    turn = 0.0
    if area is not LifeArea.SELF:
        turn = (geometry.polar(geometry.anchor(area))[1] - angle + 180.0) % 360.0 - 180.0
    for step in range(1, 41):
        share = step / 40
        candidate = geometry.cartesian(radius + (middle - radius) * share, angle + turn * share)
        if inside(geometry, candidate, area):
            return candidate
    return pull_into(geometry, point, area)


def towards_border(geometry: Geometry, point: Point, home: LifeArea, other: LifeArea) -> Point:
    """Move a point part of the way to where its region meets `other`."""
    target = geometry.anchor(other)
    crossing = point
    for step in range(1, 201):
        share = step / 200
        candidate = (
            point[0] + (target[0] - point[0]) * share,
            point[1] + (target[1] - point[1]) * share,
        )
        if geometry.region_of(candidate) is not home:
            break
        crossing = candidate
    pulled = (
        point[0] + (crossing[0] - point[0]) * BORDER_PULL,
        point[1] + (crossing[1] - point[1]) * BORDER_PULL,
    )
    return pull_into(geometry, pulled, home)


def second_area(item: ToPlace) -> LifeArea | None:
    """Another life area holding enough of the concept's weight to pull it."""
    others = sorted(
        ((weight, key) for key, weight in item.weights.items() if key != item.home.value),
        reverse=True,
    )
    if others and others[0][0] >= BORDER_PULL_WEIGHT:
        return LifeArea(others[0][1])
    return None


def _target(
    geometry: Geometry, item: ToPlace, placed: Mapping[str, Point], rng: random.Random
) -> Point:
    if item.is_self:
        return CENTRE
    # The centre of its already-placed neighbours in the same region.
    near = [
        placed[n]
        for n in sorted(item.neighbours)
        if n in placed and geometry.region_of(placed[n]) is item.home and placed[n] != CENTRE
    ]
    if near:
        centre = (sum(p[0] for p in near) / len(near), sum(p[1] for p in near) / len(near))
        # Start beside the neighbours, not on top of them.
        angle = rng.uniform(0.0, math.tau)
        point = (
            centre[0] + MIN_DISTANCE * math.cos(angle),
            centre[1] + MIN_DISTANCE * math.sin(angle),
        )
        point = pull_into(geometry, point, item.home)
    else:
        point = random_point(geometry, item.home, rng, item.band)
    other = second_area(item)
    if other:
        point = towards_border(geometry, point, item.home, other)
    return into_band(geometry, point, item.home, item.band)


def _free(point: Point, taken: Sequence[Point], gap: float) -> bool:
    return all(math.dist(point, other) >= gap for other in taken)


def _spiral(
    geometry: Geometry,
    start: Point,
    area: LifeArea,
    taken: Sequence[Point],
    gap: float,
    band: int | None = None,
) -> Point:
    """The nearest free spot to `start` inside the region, searching outwards.

    A spot in the concept's band is preferred; a full band spills into the rest of the region.
    """
    for wanted in (band, None) if band is not None else (None,):
        for ring in range(1, 80):
            radius = ring * gap * 0.5
            for step in range(ring * 8):
                angle = math.tau * step / (ring * 8)
                candidate = (
                    start[0] + radius * math.cos(angle),
                    start[1] + radius * math.sin(angle),
                )
                if (
                    in_band(candidate, area, wanted)
                    and inside(geometry, candidate, area)
                    and _free(candidate, taken, gap)
                ):
                    return candidate
    return start


def trade_places(
    geometry: Geometry,
    positions: Mapping[str, Point],
    homes: Mapping[str, LifeArea],
    bands: Mapping[str, int | None],
    moving: Sequence[str],
) -> dict[str, Point]:
    """New positions for concepts whose band changed, by exchanging places.

    A crowded band spills into the rest of its region, so the band a concept now belongs to
    may be full of concepts that belong elsewhere. Each concept in `moving` exchanges places
    with the nearest such concept, preferring one that belongs where the mover now sits.
    Two landmarks move and every spot stays in use, so nothing new overlaps. A concept with
    no one to trade with is left out of the result, for `place` to position.
    """
    now = dict(positions)
    traded: dict[str, Point] = {}
    settled = set(moving)
    for mover in sorted(moving):
        home, band, here = homes[mover], bands[mover], now[mover]
        if band is None or geometry.region_of(here) is not home:
            continue
        if in_band(here, home, band):
            traded[mover] = here
            continue
        candidates = [
            (not in_band(here, home, bands[other]), math.dist(here, point), other)
            for other, point in now.items()
            if other not in settled
            and homes.get(other) is home
            and bands.get(other) not in (None, band)
            and in_band(point, home, band)
            and not in_band(point, home, bands[other])
            and geometry.region_of(point) is home
        ]
        if not candidates:
            continue
        other = min(candidates)[2]
        now[mover], now[other] = now[other], here
        traded[mover], traded[other] = now[mover], now[other]
        settled.add(other)
    return traded


def place(
    geometry: Geometry, existing: Mapping[str, Point], new: Sequence[ToPlace]
) -> dict[str, Point]:
    """Positions for the new concepts. Existing landmarks are pinned and never move."""
    ordered = sorted(new, key=lambda item: (not item.is_self, item.key, item.id))
    # A region that holds more than fits at the usual spacing packs closer, so nothing overlaps.
    counts: dict[LifeArea, int] = {}
    for point in existing.values():
        region = geometry.region_of(point)
        if region is not None:
            counts[region] = counts.get(region, 0) + 1
    for item in ordered:
        counts[item.home] = counts.get(item.home, 0) + 1
    gaps = {area: spacing(geometry, area, count) for area, count in counts.items()}
    # A band takes what fits at that spacing; the rest go anywhere in the region.
    room = _usable_areas(geometry.seed)
    in_use: dict[tuple[LifeArea, int], int] = {}
    for point in existing.values():
        region = geometry.region_of(point)
        held = band_of(point, region) if region is not None else None
        if region is not None and held is not None:
            in_use[region, held] = in_use.get((region, held), 0) + 1
    fitted: list[ToPlace] = []
    for item in ordered:
        if item.band is not None:
            slot = (item.home, item.band)
            holds = int(room.get(slot, 0.0) / (BAND_PACKING * gaps[item.home] ** 2))
            if in_use.get(slot, 0) < holds:
                in_use[slot] = in_use.get(slot, 0) + 1
            else:
                item = replace(item, band=None)
        fitted.append(item)
    ordered = fitted
    placed: dict[str, Point] = dict(existing)
    positions: dict[str, Point] = {}
    for item in ordered:
        target = _target(geometry, item, placed, _rng(geometry.seed, item.key))
        positions[item.id] = target
        placed[item.id] = target

    # A short relaxation moves only the new landmarks until none overlap.
    movable = [item for item in ordered if not item.is_self]
    # Sorted, so the result does not depend on the order the positions were read in.
    pinned = sorted(existing.values())
    pinned += [positions[item.id] for item in ordered if item.is_self]
    for _ in range(RELAX_ROUNDS):
        moved = False
        for item in movable:
            here = positions[item.id]
            gap = gaps[item.home]
            others = pinned + [positions[o.id] for o in movable if o.id != item.id]
            push_x = push_y = 0.0
            for other in others:
                distance = math.dist(here, other)
                if distance >= gap:
                    continue
                if distance < 1e-6:
                    angle = _rng(geometry.seed, item.key + "/nudge").uniform(0.0, math.tau)
                    dx, dy = math.cos(angle), math.sin(angle)
                else:
                    dx, dy = (here[0] - other[0]) / distance, (here[1] - other[1]) / distance
                shove = (gap - distance) / 2 + 0.5
                push_x += dx * shove
                push_y += dy * shove
            if push_x or push_y:
                positions[item.id] = into_band(
                    geometry, (here[0] + push_x, here[1] + push_y), item.home, item.band
                )
                moved = True
        if not moved:
            break

    # Anything still crowded takes the nearest free spot in its region.
    settled = list(pinned)
    for item in movable:
        here = positions[item.id]
        gap = gaps[item.home]
        if not _free(here, settled, gap) or not inside(geometry, here, item.home):
            here = _spiral(geometry, here, item.home, settled, gap, item.band)
        positions[item.id] = (round(here[0], 2), round(here[1], 2))
        settled.append(positions[item.id])
    for item in ordered:
        if item.is_self:
            positions[item.id] = CENTRE
    return positions
