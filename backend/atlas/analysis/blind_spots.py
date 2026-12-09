"""Blind spots (M17-T5): what has been seen across sources and never named by the owner.

A blind spot is a concept that is still `observed` (only the therapist has named it)
or a `hypothesis` (nobody has), and whose live evidence spans two or more sources:
it has come up more than once and the owner has not said it themselves.

Left out:

- the owner's own concept;
- a concept the owner has spoken against. They have looked at it and said no, which
  is the opposite of not seeing it; a concept with evidence both ways is a tension.

A blind spot carries the status of its concept: an observation when the therapist
named it, otherwise a hypothesis. It cites the concept (`CONCERNS`), which opens to
its quotes, and takes the concept's name. No model is asked, and nothing here says
what the owner should make of it.
"""

from atlas.analysis import derived
from atlas.analysis.base import AnalysisContext, Result
from atlas.analysis.derived import Draft, Link
from atlas.domain.generated.vocabulary import (
    EvidenceStance,
    NodeType,
    RelationshipType,
    SpeakerRole,
    Status,
)
from atlas.graph.store import GraphNode, GraphStore

MIN_SOURCES = 2
CONCERNS = RelationshipType.CONCERNS.value
SAME_BY = frozenset({CONCERNS})
UNNAMED = frozenset({Status.OBSERVED.value, Status.HYPOTHESIS.value})


def find(graph: GraphStore) -> list[GraphNode]:
    found = []
    for node in graph.nodes():
        if node.is_self or node.status not in UNNAMED:
            continue
        if len(graph.sources(node.id)) < MIN_SOURCES:
            continue
        denied = any(
            evidence.speaker_role == SpeakerRole.SELF.value
            and evidence.stance == EvidenceStance.CONTRADICTS.value
            for evidence in graph.evidence(node.id)
        )
        if not denied:
            found.append(node)
    return sorted(found, key=lambda node: str(node.id))


def run(ctx: AnalysisContext) -> Result:
    found = find(ctx.graph)
    drafts = [
        Draft(name=node.name, status=node.status, links=(Link(CONCERNS, node.id),))
        for node in found
    ]
    counts = derived.replace(ctx, NodeType.BLIND_SPOT, drafts, SAME_BY)
    observed = sum(node.status == Status.OBSERVED.value for node in found)
    return Result(
        counts={
            "blind_spots": counts.pop("written"),
            **counts,
            "observed": observed,
            "hypothesis": len(found) - observed,
        }
    )
