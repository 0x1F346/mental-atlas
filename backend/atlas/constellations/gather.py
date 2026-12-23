"""How the atlas is gathered into constellations, so that a few hundred concepts read as
a few dozen named places (D-137).

Nothing here is inferred. A theme the analysis found is one constellation, made of its
members in its own life area; what no theme holds is gathered around the concept most
of it is connected to. Worked out from the map alone, so the same map always gives the
same constellations, to the map on screen and to Ljós alike.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

THEME, HUB = "theme", "hub"
# A theme is drawn from two concepts up; a gathering without a name needs three.
LEAST_IN_THEME = 2
LEAST_AROUND = 3
MOST_AROUND = 14


@dataclass(frozen=True)
class Mark:
    """A concept on the map, as far as gathering needs it. The owner is never one."""

    id: uuid.UUID
    name: str
    life_area: str
    # How many quotes stand behind it.
    weight: int


@dataclass(frozen=True)
class ThemeIn:
    id: uuid.UUID
    name: str
    life_area: str
    member_ids: Sequence[uuid.UUID]


@dataclass(frozen=True)
class Gathering:
    # What holds it together: a theme, or the concept in its middle.
    anchor_kind: str
    anchor_id: uuid.UUID
    life_area: str
    # What it is called when nobody has named it and themes are switched off.
    around: str
    theme_name: str | None
    # The most mentioned first. All of them live in `life_area`.
    member_ids: tuple[uuid.UUID, ...]


def _rank(mark: Mark) -> tuple[int, str]:
    return (-mark.weight, str(mark.id))


def gather(
    marks: Iterable[Mark],
    links: Iterable[tuple[uuid.UUID, uuid.UUID]],
    themes: Iterable[ThemeIn],
    areas: Sequence[str],
) -> list[Gathering]:
    by_id = {mark.id: mark for mark in marks}
    free = set(by_id)
    found: list[Gathering] = []

    def take(
        kind: str, anchor: uuid.UUID, area: str, members: list[Mark], theme: str | None
    ) -> None:
        ranked = sorted(members, key=_rank)
        found.append(
            Gathering(
                kind, anchor, area, f"Around {ranked[0].name}", theme,
                tuple(mark.id for mark in ranked),
            )
        )  # fmt: skip
        free.difference_update(mark.id for mark in ranked)

    for theme in themes:
        # A concept lives in one life area. A theme that reaches into another keeps its
        # members there too; they are not drawn as part of it.
        members = [
            by_id[node_id]
            for node_id in dict.fromkeys(theme.member_ids)
            if node_id in free and by_id[node_id].life_area == theme.life_area
        ]
        if len(members) >= LEAST_IN_THEME:
            take(THEME, theme.id, theme.life_area, members, theme.name)

    pairs = [(a, b) for a, b in links if a != b]
    for area in areas:
        here = {node_id for node_id in free if by_id[node_id].life_area == area}
        near: dict[uuid.UUID, set[uuid.UUID]] = {}
        for a, b in pairs:
            if a in here and b in here:
                near.setdefault(a, set()).add(b)
                near.setdefault(b, set()).add(a)
        while True:
            # The concept most of what is left is connected to.
            hub = min(
                (by_id[node_id] for node_id in here),
                key=lambda mark: (-len(near.get(mark.id, ())), *_rank(mark)),
                default=None,
            )
            if hub is None or len(near.get(hub.id, ())) + 1 < LEAST_AROUND:
                break
            around = sorted((by_id[node_id] for node_id in near[hub.id]), key=_rank)
            members = [hub, *around[: MOST_AROUND - 1]]
            inside = {mark.id for mark in members}
            # What hangs from one of these and from nothing else comes along, while
            # there is room.
            for mark in list(members):
                for other in sorted((by_id[i] for i in near.get(mark.id, ())), key=_rank):
                    if other.id in inside or len(members) >= MOST_AROUND:
                        continue
                    if near.get(other.id, set()) <= inside:
                        members.append(other)
                        inside.add(other.id)
            take(HUB, hub.id, area, members, None)
            here -= inside
            for node_id in inside:
                near.pop(node_id, None)
            for others in near.values():
                others -= inside
    return found
