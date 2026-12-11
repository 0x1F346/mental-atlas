"""The owner's overlay labels, and the frameworks they start with.

The terms below are DRAFTS written by Claude Code (D-118); the owner has not reviewed
them. They are copied into the owner's own rows the first time overlays are read, and
from then on the rows are what is shown: the owner can change any term.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from atlas.db.ids import new_id
from atlas.db.models import OverlayLabel
from atlas.domain.generated.vocabulary import CORE_TYPES, NodeType

MAX_TERM_CHARS = 60


@dataclass(frozen=True)
class Framework:
    key: str
    name: str
    terms: dict[NodeType, str]


FRAMEWORKS: tuple[Framework, ...] = (
    Framework(
        "cbt",
        "Cognitive behavioural therapy",
        {
            NodeType.SITUATION: "Situation or trigger",
            NodeType.BELIEF: "Thought or belief",
            NodeType.FEELING: "Emotion",
            NodeType.SENSATION: "Physical sensation",
            NodeType.BEHAVIOUR: "Behaviour",
        },
    ),
    Framework(
        "act",
        "Acceptance and commitment therapy",
        {
            NodeType.BELIEF: "Thought",
            NodeType.FEELING: "Feeling",
            NodeType.SENSATION: "Sensation",
            NodeType.VALUE: "Value",
            NodeType.BEHAVIOUR: "Action",
        },
    ),
    Framework(
        "nvc",
        "Nonviolent communication",
        {
            NodeType.EVENT: "Observation",
            NodeType.FEELING: "Feeling",
            NodeType.NEED: "Need",
        },
    ),
)
BY_KEY = {framework.key: framework for framework in FRAMEWORKS}


class OverlayError(Exception):
    """A request about an overlay that cannot be met. `code` is safe to log."""

    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def ensure(session: Session, user_id: uuid.UUID) -> None:
    """Give the owner the frameworks' starting terms, once. A term the owner has since
    changed is left as they wrote it."""
    if session.scalar(select(OverlayLabel.id).limit(1)) is not None:
        return
    for framework in FRAMEWORKS:
        for node_type, term in framework.terms.items():
            session.execute(
                insert(OverlayLabel)
                .values(
                    id=new_id(),
                    user_id=user_id,
                    framework=framework.key,
                    node_type=node_type.value,
                    term=term,
                )
                .on_conflict_do_nothing(constraint="uq_overlay_labels")
            )
    session.flush()


def listing(session: Session) -> dict[str, dict[str, str]]:
    """Each framework's terms by concept type, in the frameworks' own order."""
    found: dict[str, dict[str, str]] = {framework.key: {} for framework in FRAMEWORKS}
    for row in session.scalars(select(OverlayLabel).order_by(OverlayLabel.created_at)):
        if row.framework in found:
            found[row.framework][row.node_type] = row.term
    return found


def _checked(framework: str, node_type: str) -> None:
    if framework not in BY_KEY:
        raise OverlayError("framework_not_found", "No such framework.", status=404)
    if node_type not in {item.value for item in CORE_TYPES}:
        raise OverlayError("type_not_found", "No such kind of concept.", status=404)


def put(session: Session, user_id: uuid.UUID, framework: str, node_type: str, term: str) -> str:
    """Set what a concept type is called in a framework. Returns the term as stored."""
    _checked(framework, node_type)
    term = " ".join(term.split())
    if not term or len(term) > MAX_TERM_CHARS:
        raise OverlayError("term_invalid", "A term is one to sixty characters.")
    session.execute(
        insert(OverlayLabel)
        .values(id=new_id(), user_id=user_id, framework=framework, node_type=node_type, term=term)
        .on_conflict_do_update(
            constraint="uq_overlay_labels", set_={"term": term, "updated_at": func.now()}
        )
    )
    session.flush()
    return term


def remove(session: Session, framework: str, node_type: str) -> None:
    """Take a type out of a framework: it is then shown by its plain name alone."""
    _checked(framework, node_type)
    row = session.scalars(
        select(OverlayLabel).where(
            OverlayLabel.framework == framework, OverlayLabel.node_type == node_type
        )
    ).first()
    if row is not None:
        session.delete(row)
        session.flush()
