"""Tensions (M17-T4): two things that pull against each other.

Built from what the graph already holds, in three ways:

- a `CONFLICTS_WITH` relationship: the tension is between its two ends;
- a concept with evidence both for and against it: the tension is in that one
  concept, which is its only side;
- any other relationship with evidence both for and against it: the tension is
  between its two ends.

The owner's own concept is never a side: a belief about oneself that is both
supported and contradicted is a tension in the belief. Tensions with the same sides
are one tension.

A tension is the job's reading, so it is a hypothesis; it is an observation when
the therapist named the conflict and the owner did not. It is never stored as
stated, even when the owner stated the conflict: the relationship itself keeps that.
It cites its sides (`BETWEEN`), and each side opens to its own quotes. Its name is
built by code; no model is asked.
"""

import uuid

from atlas.analysis import derived
from atlas.analysis.base import AnalysisContext, Result
from atlas.analysis.derived import Draft, Link
from atlas.domain.generated.vocabulary import (
    EvidenceStance,
    NodeType,
    RelationshipType,
    Status,
)
from atlas.graph.store import GraphStore

BETWEEN = RelationshipType.BETWEEN.value
SAME_BY = frozenset({BETWEEN})
CONFLICT, CONTESTED_CONCEPT, CONTESTED_LINK = "conflict", "contested_concept", "contested_link"

type Sides = frozenset[uuid.UUID]


def contested(graph: GraphStore, item_id: uuid.UUID) -> bool:
    """Whether live evidence both backs and disputes it."""
    stances = {evidence.stance for evidence in graph.evidence(item_id)}
    return {EvidenceStance.SUPPORTS.value, EvidenceStance.CONTRADICTS.value} <= stances


def find(graph: GraphStore) -> dict[Sides, tuple[str, set[str]]]:
    """Every tension by its sides: its status, and the ways it was found."""
    owner = {node.id for node in graph.nodes() if node.is_self}
    found: dict[Sides, tuple[str, set[str]]] = {}

    def add(sides: Sides, status: str, basis: str) -> None:
        sides = frozenset(sides - owner)
        if not sides:
            return
        before, bases = found.get(sides, (Status.HYPOTHESIS.value, set()))
        observed = Status.OBSERVED.value in (before, status)
        found[sides] = (
            Status.OBSERVED.value if observed else Status.HYPOTHESIS.value,
            bases | {basis},
        )

    for edge in graph.edges():
        ends = frozenset({edge.from_id, edge.to_id})
        if edge.type == RelationshipType.CONFLICTS_WITH.value:
            named = edge.status == Status.OBSERVED.value
            add(ends, Status.OBSERVED.value if named else Status.HYPOTHESIS.value, CONFLICT)
        elif contested(graph, edge.id):
            add(ends, Status.HYPOTHESIS.value, CONTESTED_LINK)
    for node in graph.nodes():
        if not node.is_self and contested(graph, node.id):
            add(frozenset({node.id}), Status.HYPOTHESIS.value, CONTESTED_CONCEPT)
    return found


def name_of(graph: GraphStore, sides: Sides) -> str:
    names = sorted(
        (node.name for side in sides if (node := graph.node(side)) is not None), key=str.lower
    )
    return " and ".join(names) if len(names) > 1 else f"{names[0]}, both ways"


def run(ctx: AnalysisContext) -> Result:
    found = find(ctx.graph)
    drafts = [
        Draft(
            name=name_of(ctx.graph, sides),
            status=status,
            links=tuple(Link(BETWEEN, side) for side in sorted(sides, key=str)),
        )
        for sides, (status, _) in sorted(found.items(), key=lambda item: sorted(map(str, item[0])))
    ]
    counts = derived.replace(ctx, NodeType.TENSION, drafts, SAME_BY)
    by_basis = {
        basis: sum(basis in bases for _, bases in found.values())
        for basis in (CONFLICT, CONTESTED_CONCEPT, CONTESTED_LINK)
    }
    return Result(counts={"tensions": counts.pop("written"), **counts, **by_basis})
