"""The questions waiting for the owner about what they added (D-148).

`GET /questions` lists the open ones. `POST /questions/{id}/answer` turns what the owner
wrote into a source of its own, which goes through the pipeline and the review.
`POST /questions/{id}/dismiss` puts one away, with a reason if they care to give one.
"""

import datetime
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.db.models import FollowUpQuestion, Source
from atlas.domain.generated.vocabulary import NodeType, SourceKind, Status
from atlas.logging import get_logger
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers
from atlas.questions import answers, store

router = APIRouter(tags=["questions"])
log = get_logger("atlas.api.questions")

ProvidersDep = Annotated[Providers, Depends(get_providers)]


class QuestionConcept(BaseModel):
    id: uuid.UUID
    name: str
    type: NodeType
    # An inference is always shown as one (rule 11).
    is_hypothesis: bool


class QuestionOut(BaseModel):
    id: uuid.UUID
    text: str
    # What it was asked about.
    source_id: uuid.UUID
    source_title: str
    source_kind: SourceKind
    occurred_at: datetime.datetime
    concepts: list[QuestionConcept]


class AnswerIn(BaseModel):
    text: str = Field(max_length=answers.MAX_ANSWER_CHARS)

    @field_validator("text")
    @classmethod
    def says_something(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("empty")
        return value.strip()


class AnswerOut(BaseModel):
    # The source the answer became.
    source_id: uuid.UUID


class DismissIn(BaseModel):
    reason: str | None = Field(default=None, max_length=answers.MAX_REASON_CHARS)


@router.get("/questions")
def list_questions(db: DbDep) -> list[QuestionOut]:
    waiting = store.open_questions(db)
    concepts = store.concepts_of(db, waiting)
    sources = {
        source.id: source
        for source in db.scalars(
            select(Source).where(Source.id.in_({q.source_id for q in waiting}))
        )
    }
    return [
        QuestionOut(
            id=question.id,
            text=question.text,
            source_id=question.source_id,
            source_title=sources[question.source_id].title,
            source_kind=SourceKind(sources[question.source_id].kind),
            occurred_at=sources[question.source_id].occurred_at,
            concepts=[
                QuestionConcept(
                    id=node_id,
                    name=node.name,
                    type=NodeType(node.type),
                    is_hypothesis=node.status == Status.HYPOTHESIS.value,
                )
                for node_id in question.node_ids
                if (node := concepts.get(node_id)) is not None
            ],
        )
        for question in waiting
    ]


def _question(db: DbDep, question_id: uuid.UUID) -> FollowUpQuestion:
    question = db.get(FollowUpQuestion, question_id)
    if question is None:
        raise ApiError(404, "question_not_found", "No such question.")
    return question


def _closed() -> ApiError:
    return ApiError(409, "question_closed", "This question was already answered or put away.")


@router.post("/questions/{question_id}/answer", status_code=201)
def answer_question(
    question_id: uuid.UUID, body: AnswerIn, db: DbDep, auth: AuthDep, providers: ProvidersDep
) -> AnswerOut:
    question = _question(db, question_id)
    now = datetime.datetime.now(datetime.UTC)
    try:
        source = answers.answer(db, auth.user_id, providers.blobs, question, body.text, now)
    except answers.QuestionClosed:
        raise _closed() from None
    log.info("question.answered", question_id=question_id, source_id=source.id)
    return AnswerOut(source_id=source.id)


@router.post("/questions/{question_id}/dismiss", status_code=204)
def dismiss_question(question_id: uuid.UUID, body: DismissIn, db: DbDep) -> None:
    question = _question(db, question_id)
    reason = (body.reason or "").strip() or None
    try:
        answers.dismiss(db, question, reason)
    except answers.QuestionClosed:
        raise _closed() from None
    log.info("question.dismissed", question_id=question_id, with_reason=reason is not None)
