""" "What Ljós noted" (plan v2 sections 7 and 9.5; M12-T4).

Everything a conversation with Ljós put in the atlas, newest first, and everything he
noticed that is not there yet, so that nothing he keeps is hidden from the owner. Each
statement can be confirmed, corrected or removed. The verdict is the owner's and is
stored here; a correction or a removal changes the atlas, so it is queued as an item
job for the worker, the only writer to the atlas, and logged like every other edit.

These routes are the owner's, not the companion's: they use the application's session.
"""

import datetime
import uuid
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.api.routes.items import JobOut, queue_change
from atlas.db.models import (
    CompanionNote,
    Conversation,
    ConversationTurn,
    Evidence,
    Node,
    Source,
    Statement,
    StatementReview,
)
from atlas.domain.generated.vocabulary import SourceKind
from atlas.logging import get_logger
from atlas.review.edits import Action, Request, Target
from atlas.review.validate import MAX_TEXT_CHARS

router = APIRouter(tags=["noted"])
log = get_logger("atlas.api.noted")

Verdict = Literal["confirmed", "wrong", "removed"]


class NotedConcept(BaseModel):
    id: uuid.UUID
    name: str
    is_hypothesis: bool


class NotedStatement(BaseModel):
    """One thing from a conversation that is in the atlas."""

    id: uuid.UUID
    # The owner's exact words, and how the statement restates them.
    quote: str
    text: str
    said_at: datetime.datetime
    source_id: uuid.UUID
    conversation_id: uuid.UUID | None
    # The concepts on the map these words are a quote for.
    concepts: list[NotedConcept]
    # What Ljós noted about these words in the conversation, if he noted anything.
    note: str | None
    # The owner's latest verdict, where it came from and when.
    verdict: Literal["confirmed", "wrong"] | None
    verdict_origin: Literal["playback", "noted"] | None
    verdict_at: datetime.datetime | None


class NotedNote(BaseModel):
    """Something Ljós noticed that is not in the atlas: the words have not been through
    review yet, or no statement was made of them."""

    id: uuid.UUID
    conversation_id: uuid.UUID
    span: str
    text: str
    created_at: datetime.datetime
    # He read it back in the conversation, and what the owner answered.
    played_back: bool
    verdict: Literal["confirmed", "wrong"] | None


class NotedOut(BaseModel):
    statements: list[NotedStatement]
    notes: list[NotedNote]


class StatementReviewIn(BaseModel):
    verdict: Verdict
    # With `wrong`: the statement's text as the owner would put it. The quote stays.
    text: str | None = Field(default=None, max_length=MAX_TEXT_CHARS)


class StatementReviewOut(BaseModel):
    verdict: Verdict
    # The worker's job for a correction or a removal; none for a plain verdict.
    job: JobOut | None


@router.get("/noted")
def get_noted(db: DbDep) -> NotedOut:
    statements = db.scalars(
        select(Statement)
        .join(Source, Source.id == Statement.source_id)
        .where(Source.kind == SourceKind.CHAT.value)
        .order_by(Statement.said_at.desc(), Statement.id.desc())
    ).all()
    ids = [statement.id for statement in statements]
    conversation_of = {
        source_id: conversation_id
        for conversation_id, source_id in db.execute(
            select(Conversation.id, Conversation.source_id).where(
                Conversation.source_id.in_({s.source_id for s in statements})
            )
        )
    }
    concepts: dict[uuid.UUID, list[NotedConcept]] = {}
    for statement_id, node in db.execute(
        select(Evidence.statement_id, Node)
        .join(Node, Node.id == Evidence.target_id)
        .where(
            Evidence.statement_id.in_(ids),
            Evidence.target_kind == "node",
            Node.is_system.is_(False),
            Node.state == "active",
        )
        .order_by(Node.name)
    ):
        concepts.setdefault(statement_id, []).append(
            NotedConcept(id=node.id, name=node.name, is_hypothesis=node.status == "hypothesis")
        )
    latest: dict[uuid.UUID, StatementReview] = {}
    for review in db.scalars(
        select(StatementReview)
        .where(StatementReview.statement_id.in_(ids))
        .order_by(StatementReview.created_at, StatementReview.id)
    ):
        latest[review.statement_id] = review
    noted: dict[uuid.UUID, str] = {}
    for note in db.scalars(
        select(CompanionNote)
        .where(CompanionNote.statement_id.in_(ids), CompanionNote.state == "linked")
        .order_by(CompanionNote.created_at)
    ):
        if note.statement_id is not None:
            noted.setdefault(note.statement_id, note.text)

    def verdict_of(statement_id: uuid.UUID) -> StatementReview | None:
        review = latest.get(statement_id)
        return review if review is not None and review.verdict != "removed" else None

    waiting = db.execute(
        select(CompanionNote, ConversationTurn.text)
        .join(ConversationTurn, ConversationTurn.id == CompanionNote.turn_id)
        .join(Conversation, Conversation.id == CompanionNote.conversation_id)
        .where(CompanionNote.state == "provisional", Conversation.retracted_at.is_(None))
        .order_by(CompanionNote.created_at.desc(), CompanionNote.id.desc())
    ).all()
    return NotedOut(
        statements=[
            NotedStatement(
                id=s.id,
                quote=s.quote,
                text=s.text,
                said_at=s.said_at,
                source_id=s.source_id,
                conversation_id=conversation_of.get(s.source_id),
                concepts=concepts.get(s.id, []),
                note=noted.get(s.id),
                verdict=(v.verdict if (v := verdict_of(s.id)) else None),
                verdict_origin=(v.origin if v else None),
                verdict_at=v.created_at if v else None,
            )
            for s in statements
        ],
        notes=[
            NotedNote(
                id=note.id,
                conversation_id=note.conversation_id,
                span=said[note.quote_start : note.quote_end],
                text=note.text,
                created_at=note.created_at,
                played_back=note.played_back_turn_id is not None,
                verdict=note.verdict,
            )
            for note, said in waiting
        ],
    )


@router.post("/statements/{statement_id}/review")
def review_statement(
    statement_id: uuid.UUID, body: StatementReviewIn, db: DbDep, auth: AuthDep
) -> StatementReviewOut:
    """The owner's verdict on one statement: confirmed, wrong (with their own wording,
    if they give one) or removed. A removal is a soft delete and can be restored."""
    statement = db.scalar(select(Statement).where(Statement.id == statement_id))
    if statement is None:
        raise ApiError(404, "item_not_found", "No such statement.")
    job: JobOut | None = None
    if body.verdict == "removed":
        job = queue_change(db, auth.user_id, Request(Action.DELETE, Target.STATEMENT, statement_id))
    elif body.verdict == "wrong" and body.text is not None and body.text.strip():
        if body.text.strip() != statement.text:
            request = Request(
                Action.EDIT, Target.STATEMENT, statement_id, {"text": body.text.strip()}
            )
            job = queue_change(db, auth.user_id, request)
    elif body.text is not None:
        raise ApiError(422, "text_without_correction", "Only a correction carries new wording.")
    db.add(
        StatementReview(
            user_id=auth.user_id,
            statement_id=statement_id,
            verdict=body.verdict,
            origin="noted",
        )
    )
    log.info("noted.reviewed", statement_id=str(statement_id), verdict=body.verdict)
    return StatementReviewOut(verdict=body.verdict, job=job)


@router.post("/noted/notes/{note_id}/dismiss", status_code=204)
def dismiss_note(note_id: uuid.UUID, db: DbDep) -> None:
    """Drop something Ljós noticed that is not in the atlas. The owner's own words are
    untouched; if a statement is made of them later, it goes through review as usual."""
    note = db.get(CompanionNote, note_id)
    if note is None:
        raise ApiError(404, "note_not_found", "No such note.")
    if note.state == "provisional":
        note.state = "dismissed"
    log.info("noted.dismissed", note_id=str(note_id))
