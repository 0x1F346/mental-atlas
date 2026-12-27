"""Talking with Ljós: start, list, read, add a turn (streamed) and end (plan v2 section 7).

Every route here works on a companion session, which cannot write layers 2 to 4.
"""

import datetime
import uuid
from collections.abc import Iterator
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.analysis import derived
from atlas.api.deps import AuthDep, SettingsDep
from atlas.api.errors import ApiError
from atlas.companion import conversations, curiosity, greeting, journeys, topics
from atlas.companion.conversations import MAX_TURN_CHARS, ConversationError
from atlas.companion.reply import Event, reply_events
from atlas.companion.retrieval import Subject
from atlas.companion.scripts import script_of
from atlas.companion.session import companion_session
from atlas.constellations import store as constellations
from atlas.db.models import (
    CheckIn,
    CompanionNote,
    Conversation,
    ConversationTurn,
    Edge,
    Evidence,
    Node,
    Source,
    Statement,
)
from atlas.domain.generated.vocabulary import SourceKind, SourceStatus
from atlas.graph.store import load_graph
from atlas.logging import get_logger
from atlas.pipeline import chat
from atlas.providers.base import Providers
from atlas.providers.registry import get_providers

router = APIRouter(tags=["conversations"])
log = get_logger("atlas.api.conversations")

ProvidersDep = Annotated[Providers, Depends(get_providers)]
LjosState = Literal["listening", "curious", "playful", "quiet"]
# How Ljós meets the owner in one conversation: the mirror, or one of the two extra
# stances the owner can pick (M29-T1).
Stance = Literal["mirror", "coach", "challenger"]


class NdjsonResponse(StreamingResponse):
    """A stream of JSON documents, one to a line."""

    media_type = "application/x-ndjson"


def companion_db(auth: AuthDep) -> Iterator[Session]:
    """One transaction per request, scoped to the signed-in user, as the companion role."""
    with companion_session(auth.user_id) as session:
        yield session


# Committed before the response is sent, as `DbDep` is.
CompanionDb = Annotated[Session, Depends(companion_db, scope="function")]


def door(db: CompanionDb) -> None:
    """Closed while a journey is in session (plan v2 section 8.7): refused here, before
    the safety check, the context or any model is reached."""
    if journeys.in_session(db):
        raise ApiError(409, journeys.CLOSED_CODE, journeys.CLOSED_TEXT)


Door = Depends(door)


class CitedOut(BaseModel):
    """What a reply rests on: an atlas item, as a chip that opens its evidence, a
    check-in the owner made, something an analysis job worked out, which always
    shows its label, or a constellation of the map, which opens there."""

    kind: Literal["node", "edge", "statement", "check_in", "derived", "constellation"]
    id: uuid.UUID
    label: str
    status: str | None = None
    # The concept to open on the map: the item itself, or the concept a quote supports.
    node_id: uuid.UUID | None = None
    # When a cited check-in was made, for the chip to show in the owner's own time.
    at: datetime.datetime | None = None
    # For a derived item: whether it is a pattern, a tension or a blind spot.
    derived_type: Literal["pattern", "tension", "blind_spot"] | None = None
    # For a constellation: the part of life it is in, to open it on the map.
    life_area: str | None = None


class NoteOut(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    turn_id: uuid.UUID
    # The owner's exact words the note is about, and what Ljós noted.
    span: str
    text: str
    state: Literal["provisional", "linked", "dismissed"]
    statement_id: uuid.UUID | None
    created_at: datetime.datetime


class AskedOut(BaseModel):
    """The part of the owner's life a reply asked about, from the curiosity queue."""

    life_area: str
    name: str
    # The owner has said "not now" or "never" to it since.
    declined: bool = False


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
    # What a reply rests on. Items deleted since are left out.
    cited: list[CitedOut] = Field(default_factory=list)
    # The turn is the first meeting's fixed line saying what he heard is going on the map.
    handover: bool = False
    # Set when the reply asked about a part of the owner's life he knows little about;
    # the owner can answer "not now" with one press.
    asked: AskedOut | None = None


class ConversationOut(BaseModel):
    id: uuid.UUID
    started_at: datetime.datetime
    ended_at: datetime.datetime | None
    state: LjosState
    stance: Stance = "mirror"
    turn_count: int
    # The conversation's source, once the owner has said something.
    source_id: uuid.UUID | None = None
    # What Ljós heard is waiting for the owner in the review window.
    review_waiting: bool = False
    # Something from this conversation has been committed to the atlas.
    on_map: bool = False
    # This is the conversation in which the owner met Ljós.
    first_meeting: bool = False


class ConversationDetail(ConversationOut):
    turns: list[TurnOut]


class ConversationStart(BaseModel):
    # Ljós's state, when the owner picks one by hand.
    state: LjosState | None = None
    # His stance for this conversation, when the owner picks one. A new conversation
    # is a mirror without it; the first meeting is always a mirror.
    stance: Stance | None = None
    # Where in the space the conversation was opened from, such as "home".
    opened_from: str | None = Field(default=None, max_length=40)
    # "first_meeting": if the owner has not met Ljós, a new conversation begins with his
    # introduction. It changes nothing once they have met.
    # "greeting", "pick_up", "catch_up": a new conversation begins with the return
    # greeting when it asks something (plan v2 section 8.9); the last two answer the
    # choice offered after a long gap.
    opening: Literal["first_meeting", "greeting", "pick_up", "catch_up"] | None = None


class GreetingOut(BaseModel):
    """The return greeting, built from facts. It never says how long the owner was away."""

    kind: Literal["event", "thread", "new_on_map", "hello", "choice"]
    text: str
    cited: list[CitedOut] = Field(default_factory=list)
    # After a long gap: the owner picks between catching up and picking up.
    choice: bool = False


class CompanionOut(BaseModel):
    """Where the owner and Ljós stand: not met, meeting now, or met."""

    onboarding_stage: Literal["new", "meeting", "met"]
    # None until they have met; he introduces himself first.
    greeting: GreetingOut | None = None


class AboutIn(BaseModel):
    kind: Literal["node", "edge", "constellation", "derived", "statement"]
    id: uuid.UUID


class TurnIn(BaseModel):
    text: str = Field(max_length=MAX_TURN_CHARS * 2)
    # What the owner asks about from its card in the atlas (D-149). It is put before
    # Ljós for this one reply and is not stored. One no longer there is passed over.
    about: AboutIn | None = None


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
    # The owner's turn was read as "not now" to what he had asked about: the name of
    # that part of their life. It is stored as a preference and shown in settings.
    not_now: str | None = None


def asked_out(db: Session, turns: list[ConversationTurn]) -> dict[uuid.UUID, AskedOut]:
    """What each of these turns asked from the queue, for the turns that did."""
    asking = [turn.id for turn in turns if turn.role == conversations.LJOS and turn.question]
    found = curiosity.asked_in(db, asking)
    if not found:
        return {}
    off = topics.off_limits(db)
    return {
        turn_id: AskedOut(
            life_area=row.life_area,
            name=topics.area_name(row.life_area),
            declined=off.topic(row.life_area, row.topic_key),
        )
        for turn_id, row in found.items()
    }


def _turn(
    turn: ConversationTurn,
    db: Session | None = None,
    asked: dict[uuid.UUID, AskedOut] | None = None,
) -> TurnOut:
    if asked is None and db is not None:
        asked = asked_out(db, [turn])
    return TurnOut(
        asked=(asked or {}).get(turn.id),
        cited=cited_items(db, turn.cited) if db is not None and turn.cited else [],
        id=turn.id,
        idx=turn.idx,
        role=turn.role,
        text=turn.text,
        created_at=turn.created_at,
        script=script_of(turn.prompt_version) if turn.role == conversations.LJOS else None,
        offers_plan=turn.offers_plan,
        handover=turn.role == conversations.LJOS
        and turn.prompt_version in conversations.HANDOVER_VERSIONS,
    )


def cited_items(db: Session, cited: list[Any]) -> list[CitedOut]:
    """The cited items as they are now. Read through the live filter, so an item the
    owner has deleted since is simply not shown (rule 19)."""
    out: list[CitedOut] = []
    holding: dict[uuid.UUID, derived.Item] | None = None
    gathered: dict[uuid.UUID, constellations.Constellation] | None = None
    for entry in cited:
        kind, item_id = entry.get("kind"), uuid.UUID(str(entry.get("id")))
        if kind == "node":
            node = db.get(Node, item_id)
            if node is not None and node.deleted_at is None and node.state == "active":
                out.append(
                    CitedOut(
                        kind="node", id=node.id, label=node.name, status=node.status,
                        node_id=node.id,
                    )
                )  # fmt: skip
        elif kind == "edge":
            edge = db.scalar(select(Edge).where(Edge.id == item_id, Edge.state == "active"))
            if edge is not None:
                names = dict(
                    db.execute(
                        select(Node.id, Node.name).where(
                            Node.id.in_([edge.from_node_id, edge.to_node_id])
                        )
                    ).all()
                )
                if len(names) == 2:
                    label = (
                        f"{names[edge.from_node_id]} {edge.type.lower().replace('_', ' ')} "
                        f"{names[edge.to_node_id]}"
                    )
                    out.append(
                        CitedOut(
                            kind="edge", id=edge.id, label=label, status=edge.status,
                            node_id=edge.from_node_id,
                        )
                    )  # fmt: skip
        elif kind == "statement":
            statement = db.scalar(select(Statement).where(Statement.id == item_id))
            if statement is not None:
                node_id = db.scalar(
                    select(Evidence.target_id)
                    .join(Node, Node.id == Evidence.target_id)
                    .where(
                        Evidence.statement_id == statement.id,
                        Evidence.target_kind == "node",
                        Node.is_system.is_(False),
                    )
                    .limit(1)
                )
                out.append(
                    CitedOut(
                        kind="statement", id=statement.id, label=f"\u201c{statement.quote}\u201d",
                        node_id=node_id,
                    )
                )  # fmt: skip
        elif kind == "check_in":
            at = db.scalar(select(CheckIn.at).where(CheckIn.id == item_id))
            if at is not None:
                out.append(CitedOut(kind="check_in", id=item_id, label="Your check-in", at=at))
        elif kind == "derived":
            # Shown only while everything it rests on is live, with its label.
            if holding is None:
                holding = {item.id: item for item in derived.load(db, load_graph(db))}
            item = holding.get(item_id)
            if item is not None:
                out.append(
                    CitedOut(
                        kind="derived", id=item.id, label=item.name, status=item.status,
                        derived_type=item.type,
                    )
                )  # fmt: skip
        elif kind == "constellation":
            # Shown while the map still gathers it, under the name it has now.
            if gathered is None:
                gathered = {one.id: one for one in constellations.load(db, load_graph(db))}
            group = gathered.get(item_id)
            if group is not None:
                out.append(
                    CitedOut(
                        kind="constellation", id=group.id, label=group.name,
                        status="hypothesis", life_area=group.life_area,
                    )
                )  # fmt: skip
    return out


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


def _committed(db: Session) -> set[uuid.UUID]:
    """The chat sources with at least one statement in the atlas."""
    return set(
        db.scalars(
            select(Statement.source_id)
            .join(Source, Source.id == Statement.source_id)
            .where(Source.kind == SourceKind.CHAT.value)
            .distinct()
        )
    )


def _summary(
    conversation: Conversation,
    turn_count: int,
    waiting: set[uuid.UUID],
    committed: set[uuid.UUID],
) -> ConversationOut:
    return ConversationOut(
        source_id=conversation.source_id,
        review_waiting=conversation.source_id in waiting,
        on_map=conversation.source_id in committed,
        first_meeting=conversations.is_first_meeting(conversation),
        id=conversation.id,
        started_at=conversation.started_at,
        ended_at=conversation.ended_at,
        state=conversation.state,
        stance=conversation.stance,
        turn_count=turn_count,
    )


def _detail(db: Session, conversation: Conversation) -> ConversationDetail:
    turns = conversations.turns_of(db, conversation.id)
    asked = asked_out(db, turns)
    return ConversationDetail(
        **_summary(conversation, len(turns), _waiting(db), _committed(db)).model_dump(),
        turns=[_turn(turn, db, asked) for turn in turns],
    )


def _refuse(error: ConversationError) -> ApiError:
    return ApiError(error.status, error.code, error.message)


@router.post("/conversations", responses={201: {"model": ConversationDetail}}, dependencies=[Door])
def start_conversation(
    body: ConversationStart, response: Response, auth: AuthDep, db: CompanionDb
) -> ConversationDetail:
    """The conversation of this sitting: the open one if there is one (200), otherwise a
    new one (201)."""
    conversation, created = conversations.start(
        db,
        auth.user_id,
        state=body.state,
        opened_from=body.opened_from,
        opening=body.opening,
        stance=body.stance,
    )
    if created:
        response.status_code = 201
        if not conversations.is_first_meeting(conversation):
            opens_with = greeting.opening(db, body.opening)
            if opens_with is not None:
                greeting.store(db, conversation, opens_with)
        log.info("conversation.started", conversation_id=str(conversation.id))
    return _detail(db, conversation)


@router.get("/conversations", dependencies=[Door])
def list_conversations(db: CompanionDb) -> list[ConversationOut]:
    counts = dict(
        db.execute(
            select(ConversationTurn.conversation_id, func.count()).group_by(
                ConversationTurn.conversation_id
            )
        ).all()
    )
    rows = db.scalars(select(Conversation).order_by(Conversation.started_at.desc())).all()
    waiting, committed = _waiting(db), _committed(db)
    return [_summary(row, counts.get(row.id, 0), waiting, committed) for row in rows]


@router.get("/conversations/{conversation_id}", dependencies=[Door])
def get_conversation(conversation_id: uuid.UUID, db: CompanionDb) -> ConversationDetail:
    try:
        return _detail(db, conversations.get(db, conversation_id))
    except ConversationError as error:
        raise _refuse(error) from error


@router.post(
    "/conversations/{conversation_id}/turns",
    dependencies=[Door],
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

    about = Subject(body.about.kind, body.about.id) if body.about is not None else None

    def line(event: TurnEvent) -> str:
        return event.model_dump_json(exclude_none=True) + "\n"

    def lines() -> Iterator[str]:
        yield line(TurnEvent(type="owner_turn", turn=owner_turn))
        for event in reply_events(
            auth.user_id, conversation_id, providers, settings, owner_turn.id, about
        ):
            if event.natural_break:
                # Ljós marked a resting point: what he heard goes to the pipeline now.
                _batch(auth.user_id, conversation_id, 0)
            yield line(_event(auth.user_id, event))

    return NdjsonResponse(lines())


def _event(user_id: uuid.UUID, event: Event) -> TurnEvent:
    turn: TurnOut | None = None
    if event.turn is not None:
        if event.turn.cited or event.turn.question:
            with companion_session(user_id) as session:
                turn = _turn(event.turn, session)
        else:
            turn = _turn(event.turn)
    return TurnEvent(
        type=event.type,
        text=event.text,
        turn=turn,
        code=event.code,
        state=event.state,
        not_now=topics.area_name(event.not_now) if event.not_now else None,
    )


@router.get("/companion")
def get_companion(auth: AuthDep, db: CompanionDb) -> CompanionOut:
    stage: Any = conversations.companion_state(db, auth.user_id).onboarding_stage
    return CompanionOut(
        onboarding_stage=stage,
        # No greeting, and so no question, while a journey is in session.
        greeting=greeting_out(db)
        if stage == conversations.MET and not journeys.in_session(db)
        else None,
    )


def greeting_out(db: Session) -> GreetingOut:
    built = greeting.build(db)
    kind: Any = built.kind
    return GreetingOut(
        kind=kind,
        text=built.text,
        cited=cited_items(db, built.cited),
        choice=built.kind == greeting.CHOICE,
    )


@router.get("/companion/notes")
def list_notes(db: CompanionDb) -> list[NoteOut]:
    """What Ljós noted, newest first: nothing he keeps is hidden from the owner."""
    rows = db.execute(
        select(CompanionNote, ConversationTurn.text)
        .join(ConversationTurn, ConversationTurn.id == CompanionNote.turn_id)
        .order_by(CompanionNote.created_at.desc(), CompanionNote.id.desc())
    ).all()
    return [
        NoteOut(
            id=note.id,
            conversation_id=note.conversation_id,
            turn_id=note.turn_id,
            span=said[note.quote_start : note.quote_end],
            text=note.text,
            state=note.state,
            statement_id=note.statement_id,
            created_at=note.created_at,
        )
        for note, said in rows
    ]


class StanceIn(BaseModel):
    stance: Stance


@router.put("/conversations/{conversation_id}/stance", dependencies=[Door])
def set_stance(conversation_id: uuid.UUID, body: StanceIn, db: CompanionDb) -> ConversationDetail:
    """Change the stance of this conversation and of no other. Unlike starting a
    conversation, this never ends one or begins another."""
    try:
        conversation = conversations.set_stance(
            db, conversations.get(db, conversation_id), body.stance
        )
    except ConversationError as error:
        raise _refuse(error) from error
    return _detail(db, conversation)


@router.post("/conversations/{conversation_id}/end", dependencies=[Door])
def end_conversation(
    conversation_id: uuid.UUID, auth: AuthDep, db: CompanionDb
) -> ConversationDetail:
    try:
        conversation = conversations.get(db, conversation_id)
        conversations.finish(db, conversation)
    except ConversationError as error:
        raise _refuse(error) from error
    log.info("conversation.ended", conversation_id=str(conversation_id))
    detail = _detail(db, conversation)
    # The end of a conversation batches what is left of it at once.
    db.commit()
    _batch(auth.user_id, conversation_id, 0)
    return detail
