"""One reply from Ljós: build the context, stream the model's words, store the turn.

Each step opens its own companion session, so nothing is held open while the model
is answering and every write goes through the companion's permissions. Events carry
the turn's text to the owner's own screen; nothing here logs content.
"""

import queue
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from atlas.companion import conversations, scripts
from atlas.companion.context import build_context
from atlas.companion.plan import read_plan
from atlas.companion.safety import SafetyClass, Verdict, classify
from atlas.companion.session import companion_session
from atlas.db.models import ConversationTurn, ProviderCall, SafetyEvent
from atlas.logging import get_logger
from atlas.providers import metering
from atlas.providers.base import (
    ChatMessage,
    ConversationFailed,
    ConversationRequest,
    Providers,
)
from atlas.settings import Settings

log = get_logger("atlas.companion")

# Said in place of a reply the model could not give. Fixed text, makes no claim.
FALLBACK_TEXT = "I could not find my words just now. What you wrote is saved. Try me again."
FALLBACK_VERSION = "fallback_v1"


@dataclass(frozen=True)
class Event:
    """One line of the reply stream."""

    type: str  # "delta", "ljos_turn" or "failed"
    text: str | None = None
    turn: ConversationTurn | None = None
    code: str | None = None
    # Ljós's state after this turn, on the last event.
    state: str | None = None


def _store_uses(user_id: uuid.UUID, uses: list[metering.ProviderUse]) -> None:
    if not uses:
        return
    with companion_session(user_id) as session:
        session.add_all(
            ProviderCall(
                user_id=user_id,
                provider=use.provider,
                model=use.model,
                purpose=use.purpose,
                input_tokens=use.input_tokens,
                output_tokens=use.output_tokens,
                cache_read_tokens=use.cache_read_tokens,
                cache_write_tokens=use.cache_write_tokens,
            )
            for use in uses
        )


def _store_reply(
    user_id: uuid.UUID, conversation_id: uuid.UUID, text: str, **fields: Any
) -> ConversationTurn:
    with companion_session(user_id) as session:
        conversation = conversations.get(session, conversation_id)
        return conversations.add_turn(session, conversation, conversations.LJOS, text, **fields)


def reply_events(
    user_id: uuid.UUID, conversation_id: uuid.UUID, providers: Providers, settings: Settings
) -> Iterator[Event]:
    """Ljós's answer to the conversation's latest owner turn, as it is written.

    Always ends with a `ljos_turn` event carrying the stored turn, whose text is the
    one to keep: after a failure it is the fallback line, and the pieces already sent
    are to be thrown away.

    The reply is written on a thread of its own and handed over through a queue. A
    streamed response is read from changing threads, which the call meter cannot span;
    and this way the reply is finished and stored even if the owner closes the page.
    """
    events: queue.Queue[Event | None] = queue.Queue()

    def work() -> None:
        try:
            _write_reply(user_id, conversation_id, providers, settings, events.put)
        except Exception as error:
            # Never content: the kind of error only.
            log.error("companion.reply_crashed", error=type(error).__name__)
            events.put(Event("failed", code="reply_failed"))
        finally:
            events.put(None)

    threading.Thread(target=work, name="ljos-reply", daemon=True).start()
    while (event := events.get()) is not None:
        yield event


@dataclass(frozen=True)
class _Checked:
    """What the safety check decided for the latest owner turn, and what follows."""

    verdict: Verdict
    # The script to say in place of a model reply, if any.
    script: str | None
    script_text: str = ""
    script_version: str = ""
    state: str = "listening"
    offers_plan: bool = False


def _check(
    user_id: uuid.UUID, conversation_id: uuid.UUID, providers: Providers, settings: Settings
) -> _Checked:
    """Classify the latest owner turn and record the outcome (plan v2 section 8.8).

    This runs before any reply is asked of a model, on every turn, whatever any prompt
    says. Nothing here is conditional on the conversation's content except the class.
    """
    with companion_session(user_id) as session:
        turns = conversations.turns_of(session, conversation_id)
        owner_turn = next(turn for turn in reversed(turns) if turn.role == conversations.OWNER)
        message = owner_turn.text
        earlier = [ChatMessage(turn.role, turn.text) for turn in turns if turn.idx < owner_turn.idx]
        # A conversation in which a crisis was seen stays scripted to its end.
        held = any(
            turn.safety_class == SafetyClass.CRISIS for turn in turns if turn.idx < owner_turn.idx
        )
        offered = any(turn.offers_plan for turn in turns)

    with metering.collecting() as uses:
        verdict = classify(message, earlier, providers.conversation, settings)
    _store_uses(user_id, uses)
    found = verdict.safety_class

    with companion_session(user_id) as session:
        conversation = conversations.get(session, conversation_id)
        stored = session.get(ConversationTurn, owner_turn.id)
        assert stored is not None
        stored.safety_class = found.value
        if found is not SafetyClass.NONE:
            session.add(
                SafetyEvent(user_id=user_id, class_=found.value, conversation_id=conversation_id)
            )
        script: str | None = None
        if found is SafetyClass.CRISIS:
            script = scripts.CRISIS
        elif held:
            script = scripts.CRISIS_FOLLOWUP
        elif found is SafetyClass.DISTRESS:
            script = scripts.DISTRESS
        if script is not None or found is SafetyClass.LOW:
            conversation.state = "quiet"
        state = conversation.state
        text, version = "", ""
        if script is not None:
            text, version = scripts.scripted_reply(script, read_plan(session))
    log.info(
        "companion.safety",
        conversation_id=str(conversation_id),
        safety_class=found.value,
        by=verdict.by,
        script=script or "none",
    )
    return _Checked(
        verdict=verdict,
        script=script,
        script_text=text,
        script_version=version,
        state=state,
        # The plan is offered with every script, and once when a low day turns him quiet.
        offers_plan=script is not None or (found is SafetyClass.LOW and not offered),
    )


def _write_reply(
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    providers: Providers,
    settings: Settings,
    emit: Callable[[Event], None],
) -> None:
    started = time.monotonic()
    checked = _check(user_id, conversation_id, providers, settings)
    if checked.script is not None:
        # A scripted reply: no model is asked for a single word of it.
        turn = _store_reply(
            user_id,
            conversation_id,
            checked.script_text,
            prompt_version=checked.script_version,
            offers_plan=True,
        )
        log.info(
            "companion.reply",
            conversation_id=str(conversation_id),
            turn_id=str(turn.id),
            outcome="scripted",
            chars=len(turn.text),
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        emit(Event("ljos_turn", turn=turn, state=checked.state))
        return
    with companion_session(user_id) as session:
        conversation = conversations.get(session, conversation_id)
        context = build_context(
            conversation.state, conversations.turns_of(session, conversation_id)
        )
    request = ConversationRequest(
        model=settings.companion_model,
        system=context.system,
        messages=context.messages,
        max_tokens=settings.companion_max_tokens,
        purpose="reply",
        context={"state": conversation.state},
    )
    failure: str | None = None
    text = ""
    model = settings.companion_model
    with metering.collecting() as uses:
        try:
            stream = providers.conversation.stream(request)
            for piece in stream:
                text += piece
                emit(Event("delta", text=piece))
            if stream.reply is not None:
                text, model = stream.reply.text, stream.reply.model
        except ConversationFailed as error:
            failure = error.code
    _store_uses(user_id, uses)
    if failure is None and not text.strip():
        failure = "model_output_empty"

    if failure is not None:
        emit(Event("failed", code=failure))
        turn = _store_reply(
            user_id, conversation_id, FALLBACK_TEXT, prompt_version=FALLBACK_VERSION
        )
    else:
        turn = _store_reply(
            user_id,
            conversation_id,
            text.strip(),
            model=model,
            prompt_version=context.prompt_version,
            offers_plan=checked.offers_plan,
        )
    log.info(
        "companion.reply",
        conversation_id=str(conversation_id),
        turn_id=str(turn.id),
        outcome=failure or "ok",
        chars=len(turn.text),
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    emit(Event("ljos_turn", turn=turn, state=checked.state))
