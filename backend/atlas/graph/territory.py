"""The outline of a territory: a shape drawn around the landmarks of one theme.

The convex hull of the members' positions, each widened to a small circle so the
outline keeps clear of the landmarks it holds. Worked out from positions alone, so
the same positions always give the same outline.
"""

import math
from collections.abc import Sequence

Point = tuple[float, float]

PADDING = 26.0  # Map units between a member and the outline.
_AROUND = 12  # Points on the circle drawn around each member.


def _cross(o: Point, a: Point, b: Point) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def hull(points: Sequence[Point]) -> list[Point]:
    """The convex hull, by the monotone chain."""
    ordered = sorted(set(points))
    if len(ordered) < 3:
        return ordered
    lower: list[Point] = []
    for point in ordered:
        while len(lower) >= 2 and _cross(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    upper: list[Point] = []
    for point in reversed(ordered):
        while len(upper) >= 2 and _cross(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    return lower[:-1] + upper[:-1]


def outline(points: Sequence[Point], padding: float = PADDING) -> list[Point]:
    """A closed shape holding every point with `padding` to spare."""
    around = [
        (
            round(x + padding * math.cos(2 * math.pi * step / _AROUND), 1),
            round(y + padding * math.sin(2 * math.pi * step / _AROUND), 1),
        )
        for x, y in points
        for step in range(_AROUND)
    ]
    return hull(around)
