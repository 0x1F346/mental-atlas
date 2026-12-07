"""Talking with Ljós: start, list, read, add a turn (streamed) and end (plan v2 section 7).

Every route here works on a companion session, which cannot write layers 2 to 4.
"""

import datetime
import uuid
from collections.abc import Iterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.api.deps import AuthDep, SettingsDep
from atlas.api.errors import ApiError
from atlas.companion import conversations
from atlas.companion.conversations import MAX_TURN_CHARS, ConversationError
from atlas.companion.reply import Event, reply_events
from atlas.companion.scripts import script_of
from atlas.companion.session import companion_session
from atlas.db.models import Conversation, ConversationTurn, Source
from atlas.domain.generated.vocabulary import SourceKind, SourceStatus
from atlas.logging import get_logger
from atlas.pipeline import chat
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers

router = APIRouter(tags=["conversations"])
log = get_logger("atlas.api.conversations")

ProvidersDep = Annotated[Providers, Depends(get_providers)]
LjosState = Literal["listening", "curious", "playful", "quiet"]


class NdjsonResponse(StreamingResponse):
    """A stream of JSON documents, one to a line."""

    media_type = "application/x-ndjson"


def companion_db(auth: AuthDep) -> Iterator[Session]:
    """One transaction per request, scoped to the signed-in user, as the companion role."""
    with companion_session(auth.user_id) as session:
        yield session


CompanionDb = Annotated[Session, Depends(companion_db)]


class TurnOut(BaseModel):
    id: uuid.UUID
    idx: int
    role: Literal["owner", "ljos"]
    text: str
    created_at: datetime.datetime
    # Set when the turn is one of the fixed safety scripts and not a model's words. A
    # `crisis` or `crisis_followup` turn is shown with the owner's own contacts.
    script: Literal["crisis", "crisis_followup", "distress"] | None = None
    # The turn offers the bad-day plan.
    offers_plan: bool = False


class ConversationOut(BaseModel):
    id: uuid.UUID
    started_at: datetime.datetime
    ended_at: datetime.datetime | None
    state: LjosState
    turn_count: int
    # The conversation's source, once the owner has said something.
    source_id: uuid.UUID | None = None
    # What Ljós heard is waiting for the owner in the review window.
    review_waiting: bool = False


class ConversationDetail(ConversationOut):
    turns: list[TurnOut]


class ConversationStart(BaseModel):
    # Ljós's state, when the owner picks one by hand.
    state: LjosState | None = None
    # Where in the space the conversation was opened from, such as "home".
    opened_from: str | None = Field(default=None, max_length=40)


class TurnIn(BaseModel):
    text: str = Field(max_length=MAX_TURN_CHARS * 2)


class TurnEvent(BaseModel):
    """One line of the reply stream, as JSON followed by a newline.

    `owner_turn` comes first, with the stored turn. `delta` carries the next piece of
    Ljós's reply. `failed` says the reply could not be written; the pieces so far are
    to be discarded. `ljos_turn` comes last, with the stored turn whose text is kept.
    """

    type: Literal["owner_turn", "delta", "failed", "ljos_turn"]
    text: str | None = None
    turn: TurnOut | None = None
    code: str | None = None
    # Ljós's state after the reply, on `ljos_turn`.
    state: LjosState | None = None


def _turn(turn: ConversationTurn) -> TurnOut:
    return TurnOut(
        id=turn.id,
        idx=turn.idx,
        role=turn.role,
        text=turn.text,
        created_at=turn.created_at,
        script=script_of(turn.prompt_version) if turn.role == conversations.LJOS else None,
        offers_plan=turn.offers_plan,
    )


def _batch(user_id: uuid.UUID, conversation_id: uuid.UUID, delay_seconds: float) -> None:
    """Ask for the conversation's new turns to be put through the pipeline. A failure
    here never fails the conversation: the turns are stored and the next request, or a
    reprocess, picks them up."""
    try:
        chat.request_batch(user_id, conversation_id, delay_seconds=delay_seconds)
    except Exception as error:
        log.error(
            "conversation.batch_not_queued",
            conversation_id=str(conversation_id),
            error=type(error).__name__,
        )


def _waiting(db: Session) -> set[uuid.UUID]:
    return set(
        db.scalars(
            select(Source.id).where(
                Source.kind == SourceKind.CHAT.value,
                Source.status == SourceStatus.NEEDS_REVIEW.value,
            )
        )
    )


def _summary(
    conversation: Conversation, turn_count: int, waiting: set[uuid.UUID]
) -> ConversationOut:
    return ConversationOut(
        source_id=conversation.source_id,
        review_waiting=conversation.source_id in waiting,
        id=conversation.id,
        started_at=conversation.started_at,
        ended_at=conversation.ended_at,
        state=conversation.state,
        turn_count=turn_count,
    )


def _detail(db: Session, conversation: Conversation) -> ConversationDetail:
    turns = conversations.turns_of(db, conversation.id)
    return ConversationDetail(
        **_summary(conversation, len(turns), _waiting(db)).model_dump(),
        turns=[_turn(turn) for turn in turns],
    )


def _refuse(error: ConversationError) -> ApiError:
    return ApiError(error.status, error.code, error.message)


@router.post("/conversations", responses={201: {"model": ConversationDetail}})
def start_conversation(
    body: ConversationStart, response: Response, auth: AuthDep, db: CompanionDb
) -> ConversationDetail:
    """The conversation of this sitting: the open one if there is one (200), otherwise a
    new one (201)."""
    conversation, created = conversations.start(
        db, auth.user_id, state=body.state, opened_from=body.opened_from
    )
    if created:
        response.status_code = 201
        log.info("conversation.started", conversation_id=str(conversation.id))
    return _detail(db, conversation)


@router.get("/conversations")
def list_conversations(db: CompanionDb) -> list[ConversationOut]:
    counts = dict(
        db.execute(
            select(ConversationTurn.conversation_id, func.count()).group_by(
                ConversationTurn.conversation_id
            )
        ).all()
    )
    rows = db.scalars(select(Conversation).order_by(Conversation.started_at.desc())).all()
    waiting = _waiting(db)
    return [_summary(row, counts.get(row.id, 0), waiting) for row in rows]


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: uuid.UUID, db: CompanionDb) -> ConversationDetail:
    try:
        return _detail(db, conversations.get(db, conversation_id))
    except ConversationError as error:
        raise _refuse(error) from error


@router.post(
    "/conversations/{conversation_id}/turns",
    response_class=NdjsonResponse,
    responses={
        200: {
            "model": TurnEvent,
            "description": "The owner's turn, then Ljós's reply as it is written, one "
            "event to a line.",
        }
    },
)
def add_turn(
    conversation_id: uuid.UUID,
    body: TurnIn,
    auth: AuthDep,
    providers: ProvidersDep,
    settings: SettingsDep,
) -> NdjsonResponse:
    # The owner's turn is stored and committed before anything is asked of a model.
    try:
        with companion_session(auth.user_id) as session:
            owner_turn = _turn(conversations.add_owner_turn(session, conversation_id, body.text))
    except ConversationError as error:
        raise _refuse(error) from error
    # Batched once the conversation has been quiet for two minutes (plan v2 section 4).
    _batch(auth.user_id, conversation_id, chat.PAUSE_SECONDS)

    def line(event: TurnEvent) -> str:
        return event.model_dump_json(exclude_none=True) + "\n"

    def lines() -> Iterator[str]:
        yield line(TurnEvent(type="owner_turn", turn=owner_turn))
        for event in reply_events(auth.user_id, conversation_id, providers, settings):
            yield line(_event(event))

    return NdjsonResponse(lines())


def _event(event: Event) -> TurnEvent:
    return TurnEvent(
        type=event.type,
        text=event.text,
        turn=_turn(event.turn) if event.turn is not None else None,
        code=event.code,
        state=event.state,
    )


@router.post("/conversations/{conversation_id}/end")
def end_conversation(
    conversation_id: uuid.UUID, auth: AuthDep, db: CompanionDb
) -> ConversationDetail:
    try:
        conversation = conversations.end(db, conversations.get(db, conversation_id))
    except ConversationError as error:
        raise _refuse(error) from error
    log.info("conversation.ended", conversation_id=str(conversation_id))
    detail = _detail(db, conversation)
    # The end of a conversation batches what is left of it at once.
    db.commit()
    _batch(auth.user_id, conversation_id, 0)
    return detail
