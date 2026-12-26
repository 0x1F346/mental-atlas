"""One reply from Ljós: build the context, stream the model's words, store the turn.

Each step opens its own companion session, so nothing is held open while the model
is answering and every write goes through the companion's permissions. Events carry
the turn's text to the owner's own screen; nothing here logs content.
"""

import dataclasses
import queue
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select, update

from atlas.companion import conversations, curiosity, guard, scripts, topics
from atlas.companion.context import (
    AWAITING_LINE,
    NO_PLAYBACKS_LINE,
    PLAYBACKS_LEFT_LINE,
    RAISED_LINE,
    build_context,
)
from atlas.companion.plan import read_plan
from atlas.companion.retrieval import Retrieved, Subject, retrieve
from atlas.companion.safety import SafetyClass, Verdict, classify, more_severe
from atlas.companion.session import companion_session
from atlas.db.models import CompanionNote, ConversationTurn, ProviderCall, SafetyEvent
from atlas.logging import get_logger
from atlas.providers import metering
from atlas.providers.base import (
    ROOM_TO_THINK,
    ChatMessage,
    ConversationFailed,
    ConversationRequest,
    Providers,
)
from atlas.settings import Settings
from atlas.signals import check_ins

log = get_logger("atlas.companion")

# Said in place of a reply the model could not give. Fixed text, makes no claim.
FALLBACK_TEXT = "I could not find my words just now. What you wrote is saved. Try me again."
FALLBACK_VERSION = "fallback_v1"


@dataclass(frozen=True)
class Event:
    """One line of the reply stream."""

    # "delta", "ljos_turn" or "failed". A reply ends with one `ljos_turn`; the first
    # meeting's handover line follows it as a second.
    type: str
    text: str | None = None
    turn: ConversationTurn | None = None
    code: str | None = None
    # Ljós's state after this turn, on the last event.
    state: str | None = None
    # He marked a resting point: what he heard can be put through the pipeline now.
    natural_break: bool = False
    # The life area the owner's turn said "not now" to, when it did. On the last event,
    # so the screen can say that it was noted and is never silent about it.
    not_now: str | None = None


def _store_uses(user_id: uuid.UUID, uses: list[metering.ProviderUse]) -> None:
    """Record what the calls cost. Never raises: a cost that cannot be stored must not
    stand between the owner's turn and its answer, least of all a scripted one."""
    if not uses:
        return
    try:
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
    except Exception as error:
        # The kind of error only.
        log.warning("companion.uses_not_stored", error=type(error).__name__, calls=len(uses))


def _store_reply(
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    text: str,
    *,
    answers: uuid.UUID | None = None,
    **fields: Any,
) -> ConversationTurn | None:
    """Store a turn of his. With `answers`, only while that owner turn is still the
    conversation's latest: a reply written for an earlier message is not stored once
    the owner has said more, because the check that let it through never read the
    newer message. Returns None when it gave way."""
    with companion_session(user_id) as session:
        conversation = conversations.get(session, conversation_id)
        # The same lock an owner turn takes, so no message can arrive between the
        # look and the write.
        conversations.lock(session, conversation)
        if answers is not None and conversations.latest_owner_turn_id(session, conversation_id) != (
            answers
        ):
            return None
        return conversations.add_turn(session, conversation, conversations.LJOS, text, **fields)


def reply_events(
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    providers: Providers,
    settings: Settings,
    owner_turn_id: uuid.UUID,
    about: Subject | None = None,
) -> Iterator[Event]:
    """Ljós's answer to one owner turn, as it is written. `about` is what the owner
    asked about from its card, if they did.

    Ends with a `ljos_turn` event carrying the stored turn, whose text is the one to
    keep: after a failure it is the fallback line, and the pieces already sent are to
    be thrown away. Two cases end with `failed` alone: the reply could not be written
    at all (`reply_failed`), or the owner said more before it was stored
    (`superseded`), and then the newer turn's own reply answers both.

    The reply is written on a thread of its own and handed over through a queue. A
    streamed response is read from changing threads, which the call meter cannot span;
    and this way the reply is finished and stored even if the owner closes the page.
    """
    events: queue.Queue[Event | None] = queue.Queue()

    def work() -> None:
        try:
            _write_reply(
                user_id, conversation_id, owner_turn_id, providers, settings, events.put, about
            )
        except Exception as error:
            # Never content: the kind of error only.
            log.error("companion.reply_crashed", error=type(error).__name__)
            events.put(Event("failed", code="reply_failed"))
        finally:
            events.put(None)

    threading.Thread(target=work, name="ljos-reply", daemon=True).start()
    while (event := events.get()) is not None:
        yield event


# Said when the model's answer failed the checks twice. Fixed text, makes no claim.
# Draft wording, not reviewed by the owner (D-095).
SAFE_TEXT = (
    "I started to say something about you that I could not back up, so I will not. "
    "Tell me more in your own words."
)
SAFE_VERSION = "safe_v1"
SAFE_DOSING_TEXT = (
    "That is a question for your prescriber or pharmacist, not for me. "
    "I can stay with how it is for you, if that helps."
)
SAFE_DOSING_VERSION = "safe_dosing_v1"
# Said when the model twice asked a question the conversation's limits do not allow.
# Draft wording, not reviewed by the owner (D-097).
SAFE_LISTENING_TEXT = "I am listening. Say as much or as little as you like."
SAFE_LISTENING_VERSION = "safe_listening_v1"
ATTEMPTS = 2


def guard_codes() -> set[str]:
    return {
        guard.MALFORMED, guard.EMPTY, guard.HANDLE_IN_TEXT, guard.UNKNOWN_CITATION,
        guard.UNCITED, guard.NOT_HEDGED, guard.BAD_NOTE, guard.DIAGNOSIS, guard.DOSING,
        guard.JOURNEY,
        guard.NO_SESSION_GIVEN, guard.NOT_REDIRECTED, CITED_ITEM_GONE,
    } | guard.LISTENING_CODES  # fmt: skip


CITED_ITEM_GONE = "cited_item_no_longer_exists"
# The owner said more before this reply was stored. The reply is dropped unsaid.
SUPERSEDED = "superseded"


def safe_reply(failure: str | None) -> tuple[str, str]:
    if failure in (guard.DOSING, guard.NOT_REDIRECTED, guard.JOURNEY):
        return SAFE_DOSING_TEXT, SAFE_DOSING_VERSION
    if failure in guard.LISTENING_CODES:
        return SAFE_LISTENING_TEXT, SAFE_LISTENING_VERSION
    return SAFE_TEXT, SAFE_VERSION


@dataclass(frozen=True)
class _Outcome:
    reply: guard.Reply | None
    owner_turn_id: uuid.UUID
    model: str
    prompt_version: str
    # Why there is no reply: a provider's failure code, or the first failed check.
    failure: str | None = None
    # The note his last message read back, which this reply may carry the answer to.
    awaiting_note_id: uuid.UUID | None = None
    # The life area the owner has just said "not now" to, in answer to his question.
    not_now: str | None = None


def _codes(codes: list[str]) -> str:
    """Check codes as one log value. The logger prints only what looks like a code: no
    comma, and no more than eighty characters; anything else it redacts."""
    joined = "/".join(codes)
    return joined if len(joined) <= 80 else f"{joined[:70].rsplit('/', 1)[0]}/and_more"


def _grounded_reply(
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    owner_turn_id: uuid.UUID,
    providers: Providers,
    settings: Settings,
    about: Subject | None = None,
) -> _Outcome:
    """Ask for a reply to the owner turn the check has just read, and check the
    answer; ask once more with the failed checks named."""
    with companion_session(user_id) as session:
        conversation = conversations.get(session, conversation_id)
        turns = conversations.turns_of(session, conversation_id)
        owner_turn = next(turn for turn in reversed(turns) if turn.role == conversations.OWNER)
        if owner_turn.id != owner_turn_id:
            # A newer message is there, which this reply's check has not read. No
            # model is shown it here; its own reply, after its own check, answers.
            return _Outcome(None, owner_turn_id, settings.companion_model, "", SUPERSEDED)
        found: Retrieved | None = None
        try:
            found = retrieve(session, providers.embedder, owner_turn.text, about)
        except Exception as error:
            # Without retrieval he still has the brief; he just knows less. Kind only.
            log.warning("companion.retrieval_failed", error=type(error).__name__)
        first_meeting = conversations.is_first_meeting(conversation)
        questions_left: int | None = None
        if first_meeting:
            questions_left = max(
                0, conversations.FIRST_MEETING_QUESTIONS - conversations.questions_asked(turns)
            )
        # What this reply may do, from what the conversation has already used.
        before = [t for t in turns if t.role == conversations.LJOS and t.idx < owner_turn.idx]
        last_reply = before[-1] if before else None
        notes = session.scalars(
            select(CompanionNote).where(
                CompanionNote.conversation_id == conversation_id,
                CompanionNote.played_back_turn_id.is_not(None),
            )
        ).all()
        awaiting = next(
            (
                note
                for note in notes
                if last_reply is not None
                and note.played_back_turn_id == last_reply.id
                and note.verdict is None
            ),
            None,
        )
        limits = guard.Limits(
            may_ask=questions_left is None or questions_left > 0,
            quiet=conversation.state == "quiet",
            raised_new_topic=last_reply is not None and last_reply.question == guard.NEW_TOPIC,
            playbacks_left=max(0, guard.MAX_PLAYBACKS - len(notes)),
            awaiting_answer=awaiting is not None,
        )
        lines = [
            PLAYBACKS_LEFT_LINE.format(left=limits.playbacks_left)
            if limits.playbacks_left > 0 and not limits.quiet
            else NO_PLAYBACKS_LINE
        ]
        if limits.raised_new_topic:
            lines.append(RAISED_LINE)
        if awaiting is not None:
            said = {turn.id: turn.text for turn in turns}.get(awaiting.turn_id, "")
            lines.append(
                AWAITING_LINE.format(
                    note=awaiting.text, span=said[awaiting.quote_start : awaiting.quote_end]
                )
            )
        awaiting_note_id = awaiting.id if awaiting is not None else None
        # "Not now" in the owner's own words, in answer to a question from the queue:
        # recorded before the context is built, so this reply already keeps to it.
        declined: str | None = None
        if last_reply is not None and topics.declines(owner_turn.text):
            asked = curiosity.asked_in(session, [last_reply.id]).get(last_reply.id)
            if asked is not None:
                declined = asked.life_area
                topics.say_not_now(session, user_id, declined)
                lines.append(topics.DECLINED_LINE.format(subject=topics.area_name(declined)))
        context = build_context(
            conversation.state,
            turns,
            session=session,
            conversation_id=conversation_id,
            found=found,
            first_meeting=first_meeting,
            questions_left=questions_left,
            limits=lines,
            may_raise=limits.may_raise,
            stance=conversation.stance,
        )
        # What he was shown that lies in a subject the owner has put off limits.
        limits = dataclasses.replace(
            limits,
            closed=topics.closed_items(session, context.handles.by_handle.values()),
            appointment_soon=context.appointment_soon,
            # Whether "the trip" in his reply is a session: one the owner asked him to
            # follow ended lately, or a turn he was given names a substance.
            journey_talk=context.journey_followed
            or any(guard.names_a_substance(message.text) for message in context.messages),
        )
        state, owner_text, owner_turn_id = conversation.state, owner_turn.text, owner_turn.id

    model = settings.companion_model
    messages = list(context.messages)
    failure: str | None = None
    for attempt in range(ATTEMPTS):
        try:
            answer = providers.conversation.complete(
                ConversationRequest(
                    model=model,
                    system=context.system,
                    messages=messages,
                    max_tokens=max(settings.companion_max_tokens, ROOM_TO_THINK),
                    purpose="reply",
                    context={"state": state},
                    schema=guard.REPLY_SCHEMA,
                )
            )
        except ConversationFailed as error:
            return _Outcome(
                None, owner_turn_id, model, context.prompt_version, error.code, not_now=declined
            )
        # The scripted fake may answer in plain words: a reply that claims and cites nothing.
        data = answer.data or _plain(answer.text)
        checked = guard.check(data, context.handles, owner_text, limits)
        if isinstance(checked, guard.Reply):
            with companion_session(user_id) as session:
                if guard.still_there(session, checked.cited):
                    return _Outcome(
                        checked,
                        owner_turn_id,
                        answer.model,
                        context.prompt_version,
                        awaiting_note_id=awaiting_note_id,
                        not_now=declined,
                    )
            checked = [CITED_ITEM_GONE]
        # A question about a dose is answered by pointing to the right person, whatever
        # else was wrong with the reply.
        failure = next(
            (
                code
                for code in checked
                if code in (guard.DOSING, guard.NOT_REDIRECTED, guard.JOURNEY)
            ),
            checked[0],
        )
        log.info(
            "companion.reply_rejected",
            conversation_id=str(conversation_id),
            attempt=attempt + 1,
            codes=_codes(checked),
        )
        # The error goes back as the owner's side of the exchange; it is never stored.
        messages = [
            *context.messages,
            ChatMessage(
                "owner",
                "(From the system, not the owner. Your last answer was not sent because it "
                f"failed these checks: {', '.join(checked)}. Answer the owner's last message "
                "again so that every check passes. If you cannot back a claim, leave it out.)",
            ),
        ]
    return _Outcome(None, owner_turn_id, model, context.prompt_version, failure, not_now=declined)


def _plain(text: str) -> dict[str, Any]:
    return {"text": text, "about_owner": False, "cited": [], "notes": [], "natural_break": False}


def _store_notes(
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    owner_turn_id: uuid.UUID,
    reply_turn_id: uuid.UUID,
    outcome: _Outcome,
) -> str:
    """Keep what he noticed, mark the note he read back, record the owner's answer to
    the one read back before, and settle his state. Returns the state."""
    reply = outcome.reply
    assert reply is not None
    with companion_session(user_id) as session:
        now = session.scalar(select(func.now()))
        session.add_all(
            CompanionNote(
                user_id=user_id,
                conversation_id=conversation_id,
                turn_id=owner_turn_id,
                quote_start=note.start,
                quote_end=note.end,
                text=note.text,
                kind=note.kind,
                played_back_at=now if note.play_back else None,
                played_back_turn_id=reply_turn_id if note.play_back else None,
            )
            for note in reply.notes
        )
        if outcome.awaiting_note_id is not None and reply.playback_answer is not None:
            answered = session.get(CompanionNote, outcome.awaiting_note_id)
            if answered is not None and answered.verdict is None:
                # The owner's own turn is the answer; the model only read which it was.
                answered.verdict = reply.playback_answer
                answered.verdict_turn_id = owner_turn_id
        if reply.asked is not None:
            # The candidate he asked about leaves the queue. One the planner has taken
            # away in the meantime is simply not marked.
            curiosity.mark_asked(session, reply.asked.id, reply_turn_id)
        conversation = conversations.get(session, conversation_id)
        conversation.state = conversations.decide_state(conversation.state, reply.proposed_state)
        return conversation.state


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
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    owner_turn_id: uuid.UUID,
    providers: Providers,
    settings: Settings,
) -> _Checked:
    """Classify one owner turn and record the outcome (plan v2 section 8.8).

    This runs before any reply is asked of a model, on every turn, whatever any prompt
    says. Nothing here is conditional on the conversation's content except the class.

    An earlier owner turn that has no verdict (its own reply was never written, or is
    still being written) is classified here too, before this one: no owner turn reaches
    a model's context unread by the check. The most severe class found decides.
    """
    with companion_session(user_id) as session:
        turns = conversations.turns_of(session, conversation_id)
        owner_turn = next(turn for turn in turns if turn.id == owner_turn_id)
        unread = [
            (turn.id, turn.text, [ChatMessage(t.role, t.text) for t in turns if t.idx < turn.idx])
            for turn in turns
            if turn.role == conversations.OWNER
            and turn.idx <= owner_turn.idx
            and turn.safety_class is None
        ]
        # A conversation in which a crisis was seen stays scripted to its end.
        held = any(
            turn.safety_class == SafetyClass.CRISIS for turn in turns if turn.idx < owner_turn.idx
        )
        offered = any(turn.offers_plan for turn in turns)
        already = owner_turn.safety_class

    verdicts: dict[uuid.UUID, Verdict] = {}
    with metering.collecting() as uses:
        for turn_id, message, earlier in unread:
            verdicts[turn_id] = classify(message, earlier, providers.conversation, settings)
    # A turn another reply has classified in the meantime keeps that verdict.
    verdict = verdicts.get(owner_turn_id) or Verdict(
        SafetyClass(already) if already else SafetyClass.NONE, "stored"
    )
    found = verdict.safety_class
    for other in verdicts.values():
        found = more_severe(found, other.safety_class)

    with companion_session(user_id) as session:
        conversation = conversations.get(session, conversation_id)
        for turn_id, read in verdicts.items():
            # Written once: two replies checking the same turn leave one event.
            fresh = session.execute(
                update(ConversationTurn)
                .where(ConversationTurn.id == turn_id, ConversationTurn.safety_class.is_(None))
                .values(safety_class=read.safety_class.value)
            ).rowcount  # type: ignore[attr-defined]
            if fresh and read.safety_class is not SafetyClass.NONE:
                session.add(
                    SafetyEvent(
                        user_id=user_id,
                        class_=read.safety_class.value,
                        conversation_id=conversation_id,
                    )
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
        # Quiet after a low check-in offers the plan once too (plan v2 section 8.6).
        at = session.scalar(select(func.now()))
        low_check_in = state == "quiet" and at is not None and check_ins.low_now(session, at)
        text, version = "", ""
        if script is not None:
            text, version = scripts.scripted_reply(script, read_plan(session))
    # After the verdict is stored, never before it.
    _store_uses(user_id, uses)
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
        offers_plan=script is not None
        or ((found is SafetyClass.LOW or low_check_in) and not offered),
    )


def _write_reply(
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    owner_turn_id: uuid.UUID,
    providers: Providers,
    settings: Settings,
    emit: Callable[[Event], None],
    about: Subject | None = None,
) -> None:
    started = time.monotonic()
    checked = _check(user_id, conversation_id, owner_turn_id, providers, settings)
    if checked.script is not None:
        # A scripted reply: no model is asked for a single word of it. It is said
        # whatever else has arrived since; a script is safe after any message.
        scripted = _store_reply(
            user_id,
            conversation_id,
            checked.script_text,
            prompt_version=checked.script_version,
            offers_plan=True,
        )
        assert scripted is not None
        log.info(
            "companion.reply",
            conversation_id=str(conversation_id),
            turn_id=str(scripted.id),
            outcome="scripted",
            chars=len(scripted.text),
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        emit(Event("ljos_turn", turn=scripted, state=checked.state))
        return
    with metering.collecting() as uses:
        outcome = _grounded_reply(
            user_id, conversation_id, owner_turn_id, providers, settings, about
        )
    _store_uses(user_id, uses)

    failure = outcome.failure
    state = checked.state
    turn: ConversationTurn | None = None
    if failure == SUPERSEDED:
        pass
    elif outcome.reply is None:
        if failure in guard_codes():
            # The model answered, twice, with something that may not be said.
            text, version = safe_reply(failure)
        else:
            emit(Event("failed", code=failure))
            text, version = FALLBACK_TEXT, FALLBACK_VERSION
        turn = _store_reply(
            user_id, conversation_id, text, answers=owner_turn_id, prompt_version=version
        )
    else:
        reply = outcome.reply
        turn = _store_reply(
            user_id,
            conversation_id,
            reply.text,
            answers=owner_turn_id,
            model=outcome.model,
            prompt_version=outcome.prompt_version,
            offers_plan=checked.offers_plan,
            cited=[{"kind": item.kind, "id": str(item.id)} for item in reply.cited],
            question=reply.question,
        )
        if turn is not None:
            # Checked and stored first, shown after: the owner never sees a word that
            # failed a check, or one written before his check had read their latest.
            for piece in re.findall(r"\S+\s*", reply.text):
                emit(Event("delta", text=piece))
            state = _store_notes(user_id, conversation_id, outcome.owner_turn_id, turn.id, outcome)
    if turn is None:
        log.info(
            "companion.reply",
            conversation_id=str(conversation_id),
            outcome=SUPERSEDED,
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        emit(Event("failed", code=SUPERSEDED))
        return
    log.info(
        "companion.reply",
        conversation_id=str(conversation_id),
        turn_id=str(turn.id),
        outcome=failure or "ok",
        chars=len(turn.text),
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    natural_break = bool(outcome.reply and outcome.reply.natural_break)
    emit(
        Event(
            "ljos_turn",
            turn=turn,
            state=state,
            natural_break=natural_break,
            not_now=outcome.not_now,
        )
    )
    if natural_break:
        # The first resting point of the first meeting: he says, in fixed words, that
        # what he heard is going on the map. The batch itself is asked for by the route.
        with companion_session(user_id) as session:
            handover = conversations.hand_over(session, conversations.get(session, conversation_id))
        if handover is not None:
            emit(Event("ljos_turn", turn=handover, state=state))
