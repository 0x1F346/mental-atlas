"""Coverage: how much the atlas holds in each life area, and of which kinds of concept
(M15-T1, plan v2 section 8.5).

Measured from the live graph through `GraphStore`, so a soft-deleted item is never
counted (rule 19). Like region light it counts concepts and quotes and nothing else:
no date, no visit and nothing of what a quote says, so it cannot show how the owner is
doing or how often they come (rule 17). A hypothesis is a guess and not something
known: it is counted apart and never as known.

A concept counts in its home area and in every other area the owner put it in, as it
is drawn on the map. The owner's own concept is in no count.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from atlas.domain.generated.vocabulary import CORE_TYPES, LifeArea, NodeType, Status
from atlas.graph.light import region_light
from atlas.graph.store import GraphNode, GraphStore

AREAS: tuple[str, ...] = tuple(area.value for area in LifeArea)

# The concept types in two groups, which is as fine as a question to the owner gets.
# `around`: who and what is there, and what happens. `inner`: how it feels and what matters.
AROUND, INNER = "around", "inner"
GROUPS: dict[str, tuple[str, ...]] = {
    AROUND: tuple(
        t.value
        for t in (
            NodeType.PERSON,
            NodeType.GROUP,
            NodeType.SITUATION,
            NodeType.EVENT,
            NodeType.BEHAVIOUR,
            NodeType.ROLE,
        )
    ),
    INNER: tuple(
        t.value
        for t in (
            NodeType.FEELING,
            NodeType.SENSATION,
            NodeType.BELIEF,
            NodeType.NEED,
            NodeType.VALUE,
            NodeType.GOAL,
            NodeType.TRAIT,
        )
    ),
}
GROUP_OF: dict[str, str] = {t: group for group, types in GROUPS.items() for t in types}
assert set(GROUP_OF) == {t.value for t in CORE_TYPES}, "every core type is in one group"


@dataclass(frozen=True)
class Cell:
    """What is known in one area of one type, or of one group of types."""

    concepts: int = 0
    quotes: int = 0

    def plus(self, quotes: int) -> "Cell":
        return Cell(self.concepts + 1, self.quotes + quotes)


@dataclass(frozen=True)
class AreaCoverage:
    area: str
    # Known concepts (stated, observed or contested) and the quotes behind them.
    concepts: int = 0
    quotes: int = 0
    # Concepts held only as a guess. Never part of what is known.
    guesses: int = 0
    by_type: dict[str, Cell] = field(default_factory=dict)

    def of_type(self, node_type: str) -> Cell:
        return self.by_type.get(node_type, Cell())

    def of_group(self, group: str) -> Cell:
        cells = [self.of_type(t) for t in GROUPS[group]]
        return Cell(sum(c.concepts for c in cells), sum(c.quotes for c in cells))

    @property
    def light(self) -> float:
        """The same curve the map lights a region by."""
        return region_light(self.quotes)


@dataclass(frozen=True)
class Coverage:
    areas: dict[str, AreaCoverage]

    def area(self, key: str) -> AreaCoverage:
        return self.areas[key]

    def thinnest(self) -> list[AreaCoverage]:
        """Every area, the one the atlas knows least about first: fewest quotes, then
        fewest known concepts, then the vocabulary's own order."""
        return sorted(
            self.areas.values(),
            key=lambda a: (a.quotes, a.concepts, AREAS.index(a.area)),
        )


def areas_of(node: GraphNode) -> set[str]:
    """Where a concept is drawn: its home area and any other the owner put it in."""
    home = node.life_area or LifeArea.SELF.value
    return {home, *(area for area in node.also_in if area in AREAS)}


def measure(graph: GraphStore) -> Coverage:
    return measure_nodes(graph.nodes())


def measure_nodes(nodes: Sequence[GraphNode]) -> Coverage:
    concepts = dict.fromkeys(AREAS, 0)
    quotes = dict.fromkeys(AREAS, 0)
    guesses = dict.fromkeys(AREAS, 0)
    cells: dict[str, dict[str, Cell]] = {area: {} for area in AREAS}
    for node in nodes:
        if node.is_self or node.type not in GROUP_OF:
            continue
        for area in areas_of(node):
            if node.status == Status.HYPOTHESIS.value:
                guesses[area] += 1
                continue
            concepts[area] += 1
            quotes[area] += node.evidence_count
            cells[area][node.type] = cells[area].get(node.type, Cell()).plus(node.evidence_count)
    return Coverage(
        {
            area: AreaCoverage(area, concepts[area], quotes[area], guesses[area], cells[area])
            for area in AREAS
        }
    )
