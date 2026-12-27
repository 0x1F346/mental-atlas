"""The profile brief: a short page on what the atlas holds (plan v2 section 8.3).

Built by code from the live graph, with no model: each line is one concept with its
type and status, grouped by life area, most-evidenced first. So it says nothing the
atlas does not hold, and every line names the item it came from.

The worker rebuilds it after a commit and after an owner's edit. A line whose concept
has since been deleted is dropped when the brief is read (rule 19).
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import Node, ProfileBrief
from atlas.domain.generated.vocabulary import RecordState
from atlas.graph.store import GraphNode, load_graph

PER_AREA = 8
AREA_ORDER = ("self", "love", "family", "friendships", "work", "body_health")
AREA_NAMES = {
    "self": "Self",
    "love": "Love",
    "family": "Family",
    "friendships": "Friendships",
    "work": "Work & Interests",
    "body_health": "Body and health",
}
# One line of the stored body: the area, the concept's id, and what is shown.
SEPARATOR = "\t"


def estimate_tokens(text: str) -> int:
    return (len(text) + 3) // 4


def describe(node: GraphNode) -> str:
    kind = f", {node.kind}" if node.kind else ""
    seen = "once" if node.evidence_count == 1 else f"{node.evidence_count} times"
    return f"{node.name} ({node.type}{kind}; {node.status}; said or seen {seen})"


def build_body(session: Session) -> str:
    graph = load_graph(session)
    lines: list[str] = []
    for area in AREA_ORDER:
        nodes = sorted(
            (n for n in graph.nodes() if n.life_area == area and not n.is_self),
            key=lambda n: (-n.evidence_count, n.name),
        )[:PER_AREA]
        lines += [SEPARATOR.join((area, str(node.id), describe(node))) for node in nodes]
    return "\n".join(lines)


def rebuild(session: Session, user_id: uuid.UUID, run_id: uuid.UUID | None) -> ProfileBrief:
    """Write the brief again from the atlas as it is now. Worker only."""
    body = build_body(session)
    brief = session.scalar(select(ProfileBrief))
    if brief is None:
        brief = ProfileBrief(user_id=user_id, body=body, token_count=estimate_tokens(body))
        session.add(brief)
    brief.body, brief.token_count = body, estimate_tokens(body)
    brief.built_from_commit = brief.run_id = run_id
    session.flush()
    return brief


@dataclass(frozen=True)
class BriefLine:
    area: str
    node_id: uuid.UUID
    text: str


def read_lines(session: Session) -> list[BriefLine]:
    """The stored brief, without any line whose concept is no longer live."""
    body = session.scalar(select(ProfileBrief.body))
    if not body:
        return []
    parsed = []
    for line in body.splitlines():
        area, node_id, text = line.split(SEPARATOR, 2)
        parsed.append(BriefLine(area, uuid.UUID(node_id), text))
    live = set(
        session.scalars(
            select(Node.id).where(
                Node.id.in_([line.node_id for line in parsed]),
                Node.state == RecordState.ACTIVE.value,
            )
        )
    )
    return [line for line in parsed if line.node_id in live]
