"""Practices Ljós may name (plan v2 section 9.7, M24-T5): "A practice that keeps
helping can be linked to a Behaviour of kind `coping_tool` already in the atlas. Ljós
can then suggest it by name."

Only the owner makes the link, on the practices page. He is given a practice only while
it is ready (a generated draft the owner has not read is never named), and only while
the coping tool it is linked to is live in the atlas. Each line carries the coping
tool's handle, so a reply that speaks of it cites an atlas item like any other claim
(rule 14). He reads the name and nothing else: not the script, and nothing about
whether or how often the practice was done (rule 17). He writes nothing (rule 12).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.companion.handles import NODE, Handles
from atlas.db.models import Node, Practice
from atlas.domain.generated.vocabulary import NodeType, RecordState

VERSION = "practices_v1"
MAX_LINES = 5
COPING_TOOL = "coping_tool"
# Draft wording, not reviewed by the owner (M24-T5).
HEAD = (
    "Practices. The owner has linked these practices, kept in this app, to coping "
    "tools of theirs in the atlas. Each line has the handle of the coping tool. When "
    "the owner asks what might help, or is plainly looking for something to do, you "
    "may say once that the practice is there, by its name. If you do, put the handle "
    "in `cited` and never in `text`. Offer it and leave it: do not press, do not say "
    "it will work or what it will do, do not ask whether they have done it, and do "
    "not bring it up otherwise."
)


def linked(session: Session) -> list[tuple[Practice, Node]]:
    """Ready practices with a live coping tool behind them, by name."""
    rows = session.execute(
        select(Practice, Node)
        .join(Node, Node.id == Practice.coping_tool_id)
        .where(
            Practice.status == "ready",
            Node.state == RecordState.ACTIVE.value,
            Node.type == NodeType.BEHAVIOUR.value,
            Node.kind == COPING_TOOL,
        )
        .order_by(Practice.title, Practice.id)
        .limit(MAX_LINES)
    ).all()
    return [(practice, node) for practice, node in rows]


def block(session: Session, handles: Handles) -> str | None:
    """The block that names them, or None when nothing is linked."""
    rows = linked(session)
    if not rows:
        return None
    lines = [HEAD]
    for practice, node in rows:
        handle = handles.handle(NODE, node.id, node.status)
        lines.append(f'- [{handle}] {node.name}: the practice "{practice.title}"')
    return "\n".join(lines)
