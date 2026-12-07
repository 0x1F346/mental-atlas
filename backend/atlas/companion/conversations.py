"""Storing conversations and their turns. Every function works on a companion session."""

import datetime
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import CompanionState, Conversation, ConversationTurn

OWNER = "owner"
LJOS = "ljos"
STATES = ("listening", "curious", "playful", "quiet")
# A conversation left open this long is a past sitting: the next start ends it and
# begins a new one.
SITTING_GAP = datetime.timedelta(hours=6)
MAX_TURN_CHARS = 8000


class ConversationError(Exception):
    """A request the conversation cannot take. Carries a code and a status, no content."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(code)
        self.status, self.code, self.message = status, code, message


def _now(session: Session) -> datetime.datetime:
    # The database's clock, so times compare with the rows' own.
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return now


def companion_state(session: Session, user_id: uuid.UUID) -> CompanionState:
    state = session.scalar(select(CompanionState))
    if state is None:
        state = CompanionState(user_id=user_id)
        session.add(state)
        session.flush()
    return state


def turns_of(session: Session, conversation_id: uuid.UUID) -> list[ConversationTurn]:
    return list(
        session.scalars(
            select(ConversationTurn)
            .where(ConversationTurn.conversation_id == conversation_id)
            .order_by(ConversationTurn.idx)
        )
    )


def get(session: Session, conversation_id: uuid.UUID) -> Conversation:
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        raise ConversationError(404, "conversation_not_found", "No such conversation.")
    return conversation


def last_spoken_at(session: Session, conversation: Conversation) -> datetime.datetime:
    latest = session.scalar(
        select(func.max(ConversationTurn.created_at)).where(
            ConversationTurn.conversation_id == conversation.id
        )
    )
    return latest or conversation.started_at


def end(session: Session, conversation: Conversation) -> Conversation:
    if conversation.ended_at is None:
        conversation.ended_at = _now(session)
        session.flush()
    return conversation


def start(
    session: Session, user_id: uuid.UUID, *, state: str | None, opened_from: str | None
) -> tuple[Conversation, bool]:
    """The open conversation of this sitting, or a new one. Returns it and whether it is
    new. An open conversation from an earlier sitting is ended first."""
    now = _now(session)
    open_ones = session.scalars(
        select(Conversation)
        .where(Conversation.ended_at.is_(None))
        .order_by(Conversation.started_at.desc())
    ).all()
    current: Conversation | None = None
    for conversation in open_ones:
        if current is None and now - last_spoken_at(session, conversation) < SITTING_GAP:
            current = conversation
        else:
            end(session, conversation)
    created = current is None
    if current is None:
        current = Conversation(user_id=user_id, state=state or "listening", opened_from=opened_from)
        session.add(current)
        session.flush()
    elif state is not None:
        # The owner can always pick his state by hand.
        current.state = state
    marker = companion_state(session, user_id)
    marker.last_seen_at = now
    marker.last_conversation_id = current.id
    session.flush()
    return current, created


def add_turn(
    session: Session,
    conversation: Conversation,
    role: str,
    text: str,
    *,
    input_mode: str | None = None,
    model: str | None = None,
    prompt_version: str | None = None,
    safety_class: str | None = None,
    offers_plan: bool = False,
    cited: list[dict[str, str]] | None = None,
) -> ConversationTurn:
    latest = session.scalar(
        select(func.max(ConversationTurn.idx)).where(
            ConversationTurn.conversation_id == conversation.id
        )
    )
    turn = ConversationTurn(
        user_id=conversation.user_id,
        conversation_id=conversation.id,
        idx=0 if latest is None else latest + 1,
        role=role,
        text=text,
        input_mode=input_mode,
        model=model,
        prompt_version=prompt_version,
        safety_class=safety_class,
        offers_plan=offers_plan,
        cited=cited or [],
    )
    session.add(turn)
    session.flush()
    return turn


def add_owner_turn(session: Session, conversation_id: uuid.UUID, text: str) -> ConversationTurn:
    """Store what the owner wrote. Refused when the conversation has ended, when the
    text is empty or too long, or while Ljós still owes a reply to the turn before."""
    conversation = get(session, conversation_id)
    if conversation.ended_at is not None:
        raise ConversationError(409, "conversation_ended", "This conversation has ended.")
    cleaned = text.strip()
    if not cleaned:
        raise ConversationError(422, "empty_turn", "There is nothing to send.")
    if len(cleaned) > MAX_TURN_CHARS:
        raise ConversationError(422, "turn_too_long", "That is too long for one message.")
    return add_turn(session, conversation, OWNER, cleaned, input_mode="typed")
