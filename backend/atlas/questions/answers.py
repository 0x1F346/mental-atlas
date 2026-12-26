"""What the owner does with a question about an input: answer it or put it away (D-148).

An answer is the owner's own words, so it becomes a small source of its own and goes
through the pipeline and the review like any other. The question stays a question: it is
shown to extraction as context and can never be quoted (rule 13). A reason for putting a
question away is only recorded; nothing learns from it.
"""

import datetime
import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session

from atlas.db.models import FollowUpQuestion, Source
from atlas.domain.generated.vocabulary import SourceKind
from atlas.pipeline import sources
from atlas.providers.base import BlobStore
from atlas.questions.store import ANSWERED, DISMISSED, OPEN

MAX_ANSWER_CHARS = 20_000
MAX_REASON_CHARS = 300
TITLE = "Answer about {about}"


class QuestionClosed(Exception):
    """The question has been answered or put away already, or others took its place."""


def answer(
    session: Session,
    user_id: uuid.UUID,
    blobs: BlobStore,
    question: FollowUpQuestion,
    text: str,
    now: datetime.datetime,
) -> Source:
    """Store what the owner wrote as a source of its own and queue it for the pipeline."""
    _close(session, question, ANSWERED)
    about = session.get_one(Source, question.source_id)
    source = sources.create_text_source(
        session,
        user_id,
        blobs,
        kind=SourceKind.ANSWER,
        title=TITLE.format(about=about.title),
        occurred_at=now,
        text=text,
        expected_names=list(about.metadata_.get("expected_names", [])),
        # Two questions may get the same few words.
        unique=False,
    )
    question.answer_source_id = source.id
    session.flush()
    return source


def dismiss(session: Session, question: FollowUpQuestion, reason: str | None) -> None:
    _close(session, question, DISMISSED)
    question.dismiss_reason = reason
    session.flush()


def _close(session: Session, question: FollowUpQuestion, state: str) -> None:
    # Read again under a lock: it may have been closed, or replaced by a new reading of
    # its source, since the owner was shown it.
    now = session.get(FollowUpQuestion, question.id, with_for_update=True, populate_existing=True)
    if now is None or now.state != OPEN:
        raise QuestionClosed
    question.state = state
    question.closed_at = func.now()
