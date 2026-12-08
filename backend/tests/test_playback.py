"""Playback, the owner's verdicts and the limits of plan v2 section 8.5 (M12-T3).

The scripted model answers; the checks under test are code. Invented text only.
"""

import json
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.companion import conversations, guard
from atlas.companion.context import NO_PLAYBACKS_LINE, RAISED_LINE
from atlas.companion.handles import NODE, Handles
from atlas.companion.reply import SAFE_LISTENING_TEXT
from atlas.db.models import (
    CompanionNote,
    Conversation,
    ConversationTurn,
    Statement,
    StatementReview,
)
from atlas.db.session import user_session
from atlas.providers.base import ConversationRequest, Providers
from atlas.providers.fakes import ScriptedConversationModel
from tests.conftest import run_pipeline

API = "/api/v1"
LINE = "I froze in the meeting. I felt dread before the review again."
SPAN = "I felt dread before the review again"


def model_of(providers: Providers) -> ScriptedConversationModel:
    assert isinstance(providers.conversation, ScriptedConversationModel)
    return providers.conversation


def replies(providers: Providers) -> list[ConversationRequest]:
    return [r for r in model_of(providers).requests if r.purpose == "reply"]


def answer(text: str, **more: Any) -> dict[str, Any]:
    return {
        "text": text, "about_owner": False, "cited": [], "notes": [], "question": "none",
        "playback_answer": "none", "proposed_state": "same", "natural_break": False, **more,
    }  # fmt: skip


def note(span: str = SPAN, kind: str = "feeling", play_back: bool = False) -> dict[str, Any]:
    return {"span": span, "text": "Dread before a review.", "kind": kind, "play_back": play_back}


def playback(text: str = "You felt dread before the review. Do I have that right?") -> Any:
    return answer(text, notes=[note(play_back=True)], question="follow")


def start(client: TestClient, **body: Any) -> str:
    return str(client.post(f"{API}/conversations", json=body).json()["id"])


def say(client: TestClient, conversation_id: str, words: str = LINE) -> dict[str, Any]:
    sent = client.post(f"{API}/conversations/{conversation_id}/turns", json={"text": words})
    assert sent.status_code == 200, sent.text
    events = [json.loads(line) for line in sent.text.splitlines()]
    last: dict[str, Any] = events[-1]
    return last


# --- The checks themselves ------------------------------------------------------


def check(data: dict[str, Any], limits: guard.Limits | None = None) -> guard.Reply | list[str]:
    return guard.check(data, Handles(), LINE, limits)


def test_a_reply_asks_one_question_at_most() -> None:
    assert check(answer("How was it? And the day after?")) == [guard.MANY_QUESTIONS]
    assert isinstance(check(answer("How was it?", question="follow")), guard.Reply)


def test_the_text_decides_whether_a_reply_asks_and_the_mark_only_what_kind() -> None:
    followed = check(answer("How was it?", question="follow"))
    assert isinstance(followed, guard.Reply) and followed.question == guard.FOLLOW
    # Marked as asking nothing, but it asks: taken as a question he raised himself.
    unmarked = check(answer("How was it?"))
    assert isinstance(unmarked, guard.Reply) and unmarked.question == guard.NEW_TOPIC
    silent = check(answer("That sounds hard.", question="new_topic"))
    assert isinstance(silent, guard.Reply) and silent.question is None


def test_in_quiet_state_he_raises_nothing_reads_nothing_back_and_voices_no_guess() -> None:
    quiet = guard.Limits(quiet=True)
    assert check(answer("And how is work?", question="new_topic"), quiet) == [guard.QUIET_QUESTION]
    assert check(answer("And how is work?"), quiet) == [guard.QUIET_QUESTION]
    assert check(answer("I noted the dread.", notes=[note(play_back=True)]), quiet) == [
        guard.QUIET_QUESTION
    ]
    # Staying with what the owner just said is still allowed, and so is a silent note.
    stay = check(answer("Do you want to say more?", question="follow"), quiet)
    assert isinstance(stay, guard.Reply)
    assert isinstance(check(answer("I am here.", notes=[note()]), quiet), guard.Reply)

    handles = Handles()
    guess = handles.handle(NODE, uuid.uuid4(), "hypothesis")
    reply = answer("Perhaps it is shame.", about_owner=True, cited=[guess])
    assert guard.check(reply, handles, LINE, quiet) == [guard.QUIET_HYPOTHESIS]
    assert isinstance(guard.check(reply, handles, LINE, guard.Limits()), guard.Reply)


def test_he_does_not_raise_a_new_subject_in_two_replies_running() -> None:
    after = guard.Limits(raised_new_topic=True)
    assert check(answer("And your sister?", question="new_topic"), after) == [
        guard.SECOND_NEW_TOPIC
    ]
    assert isinstance(check(answer("What was that like?", question="follow"), after), guard.Reply)
    assert isinstance(check(answer("That is a lot."), after), guard.Reply)


def test_one_note_at_most_is_read_back_and_only_a_kind_that_qualifies() -> None:
    two = answer(
        "Two things.",
        notes=[note(play_back=True), note("I froze in the meeting", "belief", True)],
    )
    assert check(two) == [guard.MANY_PLAYBACKS]
    plain = answer("I noted the meeting.", notes=[note("I froze in the meeting", "other", True)])
    assert check(plain) == [guard.PLAYBACK_KIND]
    # A note whose kind the model left out or invented does not qualify either.
    unknown = answer("I noted it.", notes=[{**note(play_back=True), "kind": "fact"}])
    assert check(unknown) == [guard.PLAYBACK_KIND]
    for kind in ("belief", "feeling", "sensitive"):
        read = check(answer("Noted.", notes=[note(kind=kind, play_back=True)]))
        assert isinstance(read, guard.Reply) and read.notes[0].play_back
    used_up = guard.Limits(playbacks_left=0)
    assert check(answer("Noted.", notes=[note(play_back=True)]), used_up) == [guard.PLAYBACK_LIMIT]
    assert isinstance(check(answer("I see.", notes=[note()]), used_up), guard.Reply)


def test_an_answer_to_a_playback_is_read_only_when_one_is_waiting() -> None:
    confirmed = answer("Good.", playback_answer="confirmed")
    stray = check(confirmed)
    assert isinstance(stray, guard.Reply) and stray.playback_answer is None
    waiting = check(confirmed, guard.Limits(awaiting_answer=True))
    assert isinstance(waiting, guard.Reply) and waiting.playback_answer == "confirmed"
    unclear = check(
        answer("Say more.", playback_answer="unclear"), guard.Limits(awaiting_answer=True)
    )
    assert isinstance(unclear, guard.Reply) and unclear.playback_answer is None


@pytest.mark.parametrize(
    ("current", "proposed", "expected"),
    [
        ("listening", None, "listening"),
        ("listening", "curious", "curious"),
        ("curious", "playful", "playful"),
        ("playful", "quiet", "quiet"),
        # Nothing a model proposes brings him out of quiet.
        ("quiet", "playful", "quiet"),
        ("quiet", "listening", "quiet"),
        ("listening", "elated", "listening"),
    ],
)
def test_the_model_proposes_a_state_and_code_decides(
    current: str, proposed: str | None, expected: str
) -> None:
    assert conversations.decide_state(current, proposed) == expected


# --- Through a conversation -----------------------------------------------------


def test_a_reply_that_breaks_a_limit_is_asked_for_again_and_then_replaced(
    signed_in: TestClient, providers: Providers
) -> None:
    model_of(providers).script = [
        answer("How was it? And the day after?"),
        answer("How was it? And then?"),
    ]
    conversation = start(signed_in)
    event = say(signed_in, conversation)
    assert event["turn"]["text"] == SAFE_LISTENING_TEXT
    asked = replies(providers)
    assert len(asked) == 2 and guard.MANY_QUESTIONS in asked[1].messages[-1].text


def test_a_second_new_subject_in_a_row_is_refused_from_what_the_turns_record(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    model_of(providers).script = [
        answer("And how is your sister?", question="new_topic"),
        answer("And what about work?", question="new_topic"),
        answer("That is a lot to carry."),
    ]
    conversation = start(signed_in)
    say(signed_in, conversation, "An invented line.")
    event = say(signed_in, conversation, "She is fine.")
    assert event["turn"]["text"] == "That is a lot to carry."
    second, third = replies(providers)[1:]
    assert RAISED_LINE in second.system[1].text
    assert guard.SECOND_NEW_TOPIC in third.messages[-1].text
    with user_session(account[0]) as session:
        kinds = session.scalars(
            select(ConversationTurn.question)
            .where(ConversationTurn.role == "ljos")
            .order_by(ConversationTurn.idx)
        ).all()
    assert kinds == ["new_topic", None]


def test_a_low_turn_makes_him_quiet_and_quiet_holds_its_limits(
    signed_in: TestClient, providers: Providers
) -> None:
    model_of(providers).script = [
        answer("And how is work going?", question="new_topic"),
        answer("That sounds like a heavy day."),
    ]
    conversation = start(signed_in)
    event = say(signed_in, conversation, "It has been a heavy day.")
    assert event["state"] == "quiet" and event["turn"]["text"] == "That sounds like a heavy day."
    first, second = replies(providers)
    assert NO_PLAYBACKS_LINE in first.system[1].text
    assert guard.QUIET_QUESTION in second.messages[-1].text


def test_a_proposed_state_is_taken_and_quiet_is_not_left(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    model_of(providers).script = [
        answer("Ha. Go on.", proposed_state="playful"),
        answer("I am here.", proposed_state="quiet"),
        answer("Good.", proposed_state="playful"),
    ]
    conversation = start(signed_in)
    assert say(signed_in, conversation, "An invented joke.")["state"] == "playful"
    assert say(signed_in, conversation, "An invented second line.")["state"] == "quiet"
    assert say(signed_in, conversation, "An invented third line.")["state"] == "quiet"
    with user_session(account[0]) as session:
        assert session.scalars(select(Conversation.state)).one() == "quiet"
    assert "Your state now: quiet" in replies(providers)[2].system[1].text


def test_a_playback_is_recorded_and_the_owners_answer_becomes_their_verdict(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    model_of(providers).script = [
        playback(),
        answer("Good. I will keep it.", playback_answer="confirmed", natural_break=True),
    ]
    conversation = start(signed_in)
    read_back = say(signed_in, conversation)
    with user_session(account[0]) as session:
        kept = session.scalars(select(CompanionNote)).one()
        assert (kept.kind, kept.verdict) == ("feeling", None)
        assert str(kept.played_back_turn_id) == read_back["turn"]["id"]
        assert kept.played_back_at is not None

    say(signed_in, conversation, "Yes, that is right.")
    # The model was told which note was waiting for an answer, in the owner's own words.
    told = replies(providers)[1].system[1].text
    assert "Dread before a review." in told and SPAN in told and "at most 2 more" in told
    with user_session(account[0]) as session:
        kept = session.scalars(select(CompanionNote)).one()
        answer_turn = session.scalars(
            select(ConversationTurn).where(ConversationTurn.text == "Yes, that is right.")
        ).one()
        assert (kept.verdict, kept.verdict_turn_id) == ("confirmed", answer_turn.id)
        # Nothing is in the atlas yet, so there is no statement to hold a verdict.
        assert session.scalars(select(StatementReview)).all() == []

    # After the commit the worker carries the verdict onto the statement of those words.
    run_pipeline(providers)
    with user_session(account[0]) as session:
        kept = session.scalars(select(CompanionNote)).one()
        review = session.scalars(select(StatementReview)).one()
        assert kept.state == "linked" and review.statement_id == kept.statement_id
        assert (review.verdict, review.origin, review.correction_turn_id) == (
            "confirmed", "playback", None,
        )  # fmt: skip
        statement = session.get(Statement, review.statement_id)
        assert statement is not None and "dread" in statement.quote
        # Agreeing added no statement of its own: "Yes" is not something the owner said
        # about themselves (rule 13 keeps Ljós's words out; the chat prompt, agreement).
        assert "Yes, that is right." not in set(session.scalars(select(Statement.quote)))


def test_a_no_is_recorded_as_wrong_with_the_turn_that_corrected_it(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    model_of(providers).script = [
        playback(),
        answer("Thank you for putting me right.", playback_answer="wrong"),
    ]
    conversation = start(signed_in)
    say(signed_in, conversation)
    say(signed_in, conversation, "No, that is not it. I felt bored before the review.")
    signed_in.post(f"{API}/conversations/{conversation}/end")
    run_pipeline(providers)
    with user_session(account[0]) as session:
        correction = session.scalars(
            select(ConversationTurn).where(ConversationTurn.text.startswith("No, that is not it"))
        ).one()
        review = session.scalars(select(StatementReview)).one()
        assert (review.verdict, review.correction_turn_id) == ("wrong", correction.id)
        # The correction is an owner turn like any other and went through the pipeline.
        assert correction.segment_id is not None


def test_an_unclear_answer_records_nothing_and_a_later_reply_cannot_answer_for_it(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    model_of(providers).script = [
        playback(),
        answer("Take your time.", playback_answer="unclear"),
        answer("Good.", playback_answer="confirmed"),
    ]
    conversation = start(signed_in)
    say(signed_in, conversation)
    say(signed_in, conversation, "An invented change of subject.")
    say(signed_in, conversation, "Yes.")
    with user_session(account[0]) as session:
        assert session.scalars(select(CompanionNote.verdict)).one() is None


def test_three_notes_at_most_are_read_back_in_one_conversation(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    model_of(providers).handlers["reply"] = lambda request: playback()
    conversation = start(signed_in)
    for _ in range(guard.MAX_PLAYBACKS):
        assert say(signed_in, conversation)["turn"]["text"].startswith("You felt dread")
    before = len(replies(providers))
    assert "at most 1 more" in replies(providers)[before - 1].system[1].text

    # A fourth is refused, asked for again, and replaced by the line that only listens.
    assert say(signed_in, conversation)["turn"]["text"] == SAFE_LISTENING_TEXT
    fourth = replies(providers)[before:]
    assert NO_PLAYBACKS_LINE in fourth[0].system[1].text
    assert guard.PLAYBACK_LIMIT in fourth[1].messages[-1].text
    with user_session(account[0]) as session:
        played = session.scalars(
            select(CompanionNote).where(CompanionNote.played_back_turn_id.is_not(None))
        ).all()
        assert len(played) == guard.MAX_PLAYBACKS
    # A new conversation has its own three.
    signed_in.post(f"{API}/conversations/{conversation}/end")
    assert say(signed_in, start(signed_in))["turn"]["text"].startswith("You felt dread")


def test_a_note_whose_statement_a_reprocess_took_away_is_linked_again(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    model_of(providers).script = [answer("That sounds hard.", notes=[note()])]
    conversation = start(signed_in)
    say(signed_in, conversation)
    source_id = signed_in.post(f"{API}/conversations/{conversation}/end").json()["source_id"]
    run_pipeline(providers)
    with user_session(account[0]) as session:
        first = session.scalars(select(CompanionNote.statement_id)).one()
        assert first is not None
    assert (
        signed_in.post(
            f"{API}/sources/{source_id}/reprocess", json={"stage": "statements"}
        ).status_code
        < 300
    )
    run_pipeline(providers)
    with user_session(account[0]) as session:
        kept = session.scalars(select(CompanionNote)).one()
        assert kept.state == "linked" and kept.statement_id not in (None, first)
