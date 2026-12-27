"""Storing conversations and their turns. Every function works on a companion session."""

import datetime
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.companion.prompts import load_prompt, prompt_version
from atlas.db.models import CompanionState, Conversation, ConversationTurn
from atlas.signals import check_ins

OWNER = "owner"
LJOS = "ljos"
# The first meeting (plan v2 section 8.5): `new` until Ljós has introduced himself,
# `meeting` while that first conversation runs, `met` once he has said he is putting
# what he heard on the map.
NEW, MEETING, MET = "new", "meeting", "met"
FIRST_MEETING = "first_meeting"
SCRIPT_VERSION = 2
OPENING_VERSION = prompt_version(FIRST_MEETING, SCRIPT_VERSION)
HANDOVER = "handover"
HANDOVER_VERSION = prompt_version(HANDOVER, SCRIPT_VERSION)
# A conversation from before still holds the line as it was worded then.
HANDOVER_VERSIONS = frozenset(
    prompt_version(HANDOVER, version) for version in range(1, SCRIPT_VERSION + 1)
)
# He asks no more than this many questions in the first sitting.
FIRST_MEETING_QUESTIONS = 5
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


def set_stance(session: Session, conversation: Conversation, stance: str) -> Conversation:
    """The owner picks how Ljós meets them in this conversation, from here on. An ended
    conversation keeps the stance it had, and the first meeting is always the mirror."""
    if conversation.ended_at is not None:
        raise ConversationError(409, "conversation_ended", "That conversation has ended.")
    if is_first_meeting(conversation):
        raise ConversationError(409, "first_meeting", "The first meeting has one stance.")
    conversation.stance = stance
    session.flush()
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


def decide_state(current: str, proposed: str | None) -> str:
    """Ljós's state after a reply that proposed one (plan v2 section 8.6): the model
    proposes and code decides. He can always go quiet. Nothing a model proposes brings
    him out of quiet; the owner does that, or a new conversation."""
    if proposed is None or proposed not in STATES:
        return current
    if proposed == "quiet" or current != "quiet":
        return proposed
    return current


def is_first_meeting(conversation: Conversation) -> bool:
    return conversation.opened_from == FIRST_MEETING


def questions_asked(turns: list[ConversationTurn]) -> int:
    """How many of Ljós's own replies in these turns asked something. His scripts are
    fixed text and do not count."""
    return sum(
        1 for turn in turns if turn.role == LJOS and turn.model is not None and "?" in turn.text
    )


def hand_over(session: Session, conversation: Conversation) -> ConversationTurn | None:
    """In the first meeting, once: Ljós says he is putting what he heard on the map
    (plan v2 section 8.5, step 4), and the meeting is over. None when it does not apply."""
    if not is_first_meeting(conversation):
        return None
    marker = companion_state(session, conversation.user_id)
    if marker.onboarding_stage != MEETING:
        return None
    turns = turns_of(session, conversation.id)
    if not any(turn.role == OWNER for turn in turns):
        return None
    if any(turn.safety_class in ("crisis", "distress") for turn in turns):
        # A hard conversation is not the moment to talk about the map. The meeting is
        # over all the same; what was said still goes through review like any other.
        marker.onboarding_stage = MET
        session.flush()
        return None
    marker.onboarding_stage = MET
    return add_turn(
        session,
        conversation,
        LJOS,
        load_prompt(HANDOVER, SCRIPT_VERSION),
        prompt_version=HANDOVER_VERSION,
    )


def finish(session: Session, conversation: Conversation) -> ConversationTurn | None:
    """End a conversation. A first meeting in which the owner said something ends with
    the handover; one in which they said nothing leaves Ljós still to be met."""
    if conversation.ended_at is not None:
        return None
    handover = hand_over(session, conversation)
    if is_first_meeting(conversation):
        marker = companion_state(session, conversation.user_id)
        if marker.onboarding_stage == MEETING:
            marker.onboarding_stage = NEW
    end(session, conversation)
    return handover


def start(
    session: Session,
    user_id: uuid.UUID,
    *,
    state: str | None,
    opened_from: str | None,
    opening: str | None = None,
    stance: str | None = None,
) -> tuple[Conversation, bool]:
    """The open conversation of this sitting, or a new one. Returns it and whether it is
    new. An open conversation from an earlier sitting is ended first.

    With `opening` set to the first meeting, and only if the owner has not met Ljós, a
    new conversation begins with his scripted introduction."""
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
            finish(session, conversation)
    created = current is None
    marker = companion_state(session, user_id)
    if current is None:
        meets = opening == FIRST_MEETING and marker.onboarding_stage == NEW
        # A low check-in starts him quiet (plan v2 section 8.6), unless the owner picks.
        low = state is None and check_ins.low_now(session, now)
        current = Conversation(
            user_id=user_id,
            state=state or ("quiet" if low else "listening"),
            # The first meeting is always the mirror.
            stance="mirror" if meets else (stance or "mirror"),
            opened_from=FIRST_MEETING if meets else opened_from,
        )
        session.add(current)
        session.flush()
        if meets:
            add_turn(
                session,
                current,
                LJOS,
                load_prompt(FIRST_MEETING, SCRIPT_VERSION),
                prompt_version=OPENING_VERSION,
            )
            marker.onboarding_stage = MEETING
    else:
        if state is not None:
            # The owner can always pick his state by hand.
            current.state = state
        if stance is not None and not is_first_meeting(current):
            # And his stance, for the conversation from here on.
            current.stance = stance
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
    question: str | None = None,
) -> ConversationTurn:
    # One writer at a time per conversation, so two turns never take the same place.
    lock(session, conversation)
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
        question=question,
    )
    session.add(turn)
    session.flush()
    return turn


def lock(session: Session, conversation: Conversation) -> None:
    """Hold the conversation's row until the transaction ends."""
    session.execute(
        select(Conversation.id).where(Conversation.id == conversation.id).with_for_update()
    )


def latest_owner_turn_id(session: Session, conversation_id: uuid.UUID) -> uuid.UUID | None:
    return session.scalar(
        select(ConversationTurn.id)
        .where(ConversationTurn.conversation_id == conversation_id, ConversationTurn.role == OWNER)
        .order_by(ConversationTurn.idx.desc())
        .limit(1)
    )


def add_owner_turn(session: Session, conversation_id: uuid.UUID, text: str) -> ConversationTurn:
    """Store what the owner wrote. Refused when the conversation has ended, or when the
    text is empty or too long. Never refused because Ljós still owes a reply: the
    owner's words are always taken, and a reply still being written for the turn
    before gives way to this one (`reply.SUPERSEDED`)."""
    conversation = get(session, conversation_id)
    if conversation.ended_at is not None:
        raise ConversationError(409, "conversation_ended", "This conversation has ended.")
    cleaned = text.strip()
    if not cleaned:
        raise ConversationError(422, "empty_turn", "There is nothing to send.")
    if len(cleaned) > MAX_TURN_CHARS:
        raise ConversationError(422, "turn_too_long", "That is too long for one message.")
    return add_turn(session, conversation, OWNER, cleaned, input_mode="typed")


def quiet_for_low_check_in(session: Session) -> int:
    """Move the open conversations to quiet after a low check-in. Returns how many.
    The owner can still pick another state by hand afterwards."""
    rows = session.scalars(
        select(Conversation).where(Conversation.ended_at.is_(None), Conversation.state != "quiet")
    ).all()
    for conversation in rows:
        conversation.state = "quiet"
    session.flush()
    return len(rows)
