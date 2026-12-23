"""The network graph view (M29-T3; v1 plan phase 3): "read-only views over the same
API". The concepts and the relationships between them, with no regions and no places:
the page lays them out. It reads through `GraphStore`, so a deleted item is not in it
(rule 19), and a hypothesis carries its label."""

import uuid

from fastapi import APIRouter
from pydantic import BaseModel

from atlas.api.routes.map import GraphDep, NodeSummary, summary_of
from atlas.domain import rules
from atlas.domain.generated.vocabulary import LifeArea, NodeType, RelationshipType, Status

router = APIRouter(tags=["network"])

# How many concepts one drawing holds: those with the most behind them.
MAX_NODES = 250


class NetworkNode(NodeSummary):
    life_area: LifeArea
    evidence_count: int


class NetworkEdge(BaseModel):
    edge_id: uuid.UUID
    type: RelationshipType
    from_id: uuid.UUID
    to_id: uuid.UUID
    status: Status
    status_line: str
    is_hypothesis: bool


class NetworkOut(BaseModel):
    nodes: list[NetworkNode]
    # Only relationships whose two ends are both among `nodes`.
    edges: list[NetworkEdge]
    # How many concepts there are in all; more than `nodes` when the drawing is cut.
    total: int


@router.get("/network")
def get_network(graph: GraphDep) -> NetworkOut:
    """The owner's concepts and what relates them. The owner's own node is left out: it
    touches nearly everything and would hide the rest."""
    found = [
        node
        for node in graph.nodes()
        if not node.is_system and not node.is_self and node.type != NodeType.UNSORTED.value
    ]
    found.sort(key=lambda node: (-node.evidence_count, node.name.casefold(), str(node.id)))
    kept = found[:MAX_NODES]
    ids = {node.id for node in kept}
    edges = [edge for edge in graph.edges() if edge.from_id in ids and edge.to_id in ids]
    edges.sort(key=lambda edge: str(edge.id))
    return NetworkOut(
        nodes=[
            NetworkNode(
                **summary_of(node).model_dump(),
                life_area=LifeArea(node.life_area) if node.life_area else LifeArea.SELF,
                evidence_count=node.evidence_count,
            )
            for node in kept
        ],
        edges=[
            NetworkEdge(
                edge_id=edge.id,
                type=RelationshipType(edge.type),
                from_id=edge.from_id,
                to_id=edge.to_id,
                status=Status(edge.status),
                status_line=rules.status_line(Status(edge.status)),
                is_hypothesis=Status(edge.status) is Status.HYPOTHESIS,
            )
            for edge in edges
        ],
        total=len(found),
    )
