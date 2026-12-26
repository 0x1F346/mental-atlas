"""The questions about an input, as they are kept: which are open, what they are about,
and which one an answer was written to (D-148). Reads only, so that the pipeline, the
worker and the API can all use it."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.companion import topics
from atlas.db.models import FollowUpQuestion, Node, Source
from atlas.domain.generated.vocabulary import RecordState, SourceKind

OPEN, ANSWERED, DISMISSED = "open", "answered", "dismissed"
MAX_QUESTION_CHARS = 400


def concepts_of(session: Session, questions: list[FollowUpQuestion]) -> dict[uuid.UUID, Node]:
    """The live concepts these questions are about."""
    ids = {node_id for question in questions for node_id in question.node_ids}
    found = session.scalars(
        select(Node).where(Node.id.in_(ids), Node.state == RecordState.ACTIVE.value)
    )
    return {node.id: node for node in found}


def open_questions(session: Session) -> list[FollowUpQuestion]:
    """The questions waiting for the owner, newest input first."""
    waiting = list(
        session.scalars(
            select(FollowUpQuestion)
            .join(Source, Source.id == FollowUpQuestion.source_id)
            .where(FollowUpQuestion.state == OPEN)
            .order_by(Source.occurred_at.desc(), FollowUpQuestion.created_at, FollowUpQuestion.id)
        )
    )
    return may_be_shown(session, waiting)


def may_be_shown(session: Session, questions: list[FollowUpQuestion]) -> list[FollowUpQuestion]:
    """Those about nothing that has left the atlas and nothing that is off limits: a
    question names what it is about, to whoever reads it, a model included (rule 19)."""
    shown = set(concepts_of(session, questions))
    shown -= topics.closed_nodes(session, shown)
    return [question for question in questions if shown.issuperset(question.node_ids)]


def question_answered_by(session: Session, source: Source) -> str | None:
    """The question a source of kind `answer` was written to, while it may be shown."""
    if source.kind != SourceKind.ANSWER.value:
        return None
    asked = session.scalars(
        select(FollowUpQuestion).where(FollowUpQuestion.answer_source_id == source.id)
    )
    return next((question.text for question in may_be_shown(session, list(asked))), None)
