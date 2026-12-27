"""The first meeting with Ljós (M12-T2, plan v2 section 8.5). Invented text only."""

import json
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.companion import conversations, guard
from atlas.companion.context import NO_QUESTIONS_LINE, OPENED_LINE
from atlas.companion.prompts import load_prompt
from atlas.companion.reply import SAFE_LISTENING_TEXT
from atlas.db.models import CompanionState, ConversationTurn, Job, Segment
from atlas.db.session import user_session
from atlas.providers.base import ConversationRequest, Providers
from atlas.providers.fakes import ScriptedConversationModel
from tests.conftest import run_pipeline

API = "/api/v1"
OPENING = load_prompt("first_meeting", 2)
HANDOVER = load_prompt("handover", 2)


def model_of(providers: Providers) -> ScriptedConversationModel:
    assert isinstance(providers.conversation, ScriptedConversationModel)
    return providers.conversation


def replies(providers: Providers) -> list[ConversationRequest]:
    return [r for r in model_of(providers).requests if r.purpose == "reply"]


def answer(text: str, **more: Any) -> dict[str, Any]:
    return {
        "text": text, "about_owner": False, "cited": [], "notes": [],
        "natural_break": False, **more,
    }  # fmt: skip


def meet(client: TestClient) -> dict[str, Any]:
    started = client.post(f"{API}/conversations", json={"opening": "first_meeting"})
    assert started.status_code in (200, 201), started.text
    found: dict[str, Any] = started.json()
    return found


def say(client: TestClient, conversation_id: str, words: str) -> list[dict[str, Any]]:
    sent = client.post(f"{API}/conversations/{conversation_id}/turns", json={"text": words})
    assert sent.status_code == 200, sent.text
    return [json.loads(line) for line in sent.text.splitlines()]


def stage(client: TestClient) -> str:
    return str(client.get(f"{API}/companion").json()["onboarding_stage"])


def test_the_opening_is_two_sentences_on_who_he_is_and_the_owners_own_first_line() -> None:
    introduction, invitation = OPENING.split("\n\n")
    assert introduction.count(".") == 2 and "Ljós" in introduction and "an AI" in introduction
    # What he does with what he hears: it goes on the map, and the owner can change it.
    assert "your atlas" in introduction and "remove" in introduction
    assert invitation == "Hey, tell me about yourself!"


def test_someone_who_has_not_met_ljos_is_met_with_his_introduction(
    signed_in: TestClient, providers: Providers
) -> None:
    assert stage(signed_in) == "new"
    assert signed_in.get(f"{API}/home").json()["ljos"]["met"] is False
    conversation = meet(signed_in)
    assert conversation["first_meeting"] is True
    assert [(t["role"], t["text"]) for t in conversation["turns"]] == [("ljos", OPENING)]
    assert stage(signed_in) == "meeting"
    assert signed_in.get(f"{API}/home").json()["ljos"]["met"] is True
    # No model wrote a word of it.
    assert model_of(providers).requests == []
    # Asking again returns the same conversation and no second introduction.
    assert [t["text"] for t in meet(signed_in)["turns"]] == [OPENING]


def test_a_conversation_started_without_asking_to_meet_has_no_introduction(
    signed_in: TestClient,
) -> None:
    started = signed_in.post(f"{API}/conversations", json={"opened_from": "talk"}).json()
    assert started["turns"] == [] and started["first_meeting"] is False
    assert stage(signed_in) == "new"


def test_the_model_is_told_what_he_opened_with_and_that_this_is_the_first_meeting(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    conversation = meet(signed_in)
    say(signed_in, conversation["id"], "I repair bicycles and I have a dog.")
    request = replies(providers)[0]
    # The turns sent begin with the owner's; his opening is in a block of its own.
    assert [m.role for m in request.messages] == ["owner"]
    rules = request.system[1].text
    assert "first meeting" in rules and f"{OPENED_LINE}\n{OPENING}" in rules
    assert "at most 5 more question(s)" in rules
    with user_session(account[0]) as session:
        said = session.scalars(
            select(ConversationTurn)
            .where(ConversationTurn.role == "ljos")
            .order_by(ConversationTurn.idx)
        ).all()
        assert said[-1].prompt_version == "persona_v2+grounding_v4+meeting_v1"


def test_he_asks_no_more_than_five_questions_in_the_first_sitting(
    signed_in: TestClient, providers: Providers
) -> None:
    conversation = meet(signed_in)
    model_of(providers).handlers["reply"] = lambda request: answer(
        "And what else is there?", question="follow"
    )
    for index in range(conversations.FIRST_MEETING_QUESTIONS):
        events = say(signed_in, conversation["id"], f"An invented thing, number {index}.")
        assert events[-1]["turn"]["text"] == "And what else is there?"
    before = len(replies(providers))
    assert before == conversations.FIRST_MEETING_QUESTIONS

    # A sixth question is refused, asked for again with the reason, and then replaced.
    events = say(signed_in, conversation["id"], "One more invented thing.")
    asked = replies(providers)[before:]
    assert len(asked) == 2
    assert NO_QUESTIONS_LINE in asked[0].system[1].text
    assert guard.QUESTION_LIMIT in asked[1].messages[-1].text
    assert events[-1]["turn"]["text"] == SAFE_LISTENING_TEXT
    assert "?" not in SAFE_LISTENING_TEXT

    # A reply without a question still goes through.
    model_of(providers).handlers["reply"] = lambda request: answer("That is a full life.")
    events = say(signed_in, conversation["id"], "And a last invented thing.")
    assert events[-1]["turn"]["text"] == "That is a full life."


def test_the_limit_on_questions_belongs_to_the_first_meeting_only(
    signed_in: TestClient, providers: Providers
) -> None:
    conversation = signed_in.post(f"{API}/conversations", json={}).json()
    model_of(providers).handlers["reply"] = lambda request: answer(
        "And what else is there?", question="follow"
    )
    for index in range(conversations.FIRST_MEETING_QUESTIONS + 2):
        events = say(signed_in, conversation["id"], f"An invented thing, number {index}.")
        assert events[-1]["turn"]["text"] == "And what else is there?"
    assert "more question" not in replies(providers)[-1].system[1].text


def test_at_the_first_resting_point_he_says_it_is_going_on_the_map_and_the_batch_is_queued(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    conversation = meet(signed_in)
    model_of(providers).script = [
        answer("A dog and a workshop. That sounds like a good day."),
        answer("I will keep that.", natural_break=True),
        answer("Go on.", natural_break=True),
    ]
    events = say(signed_in, conversation["id"], "I repair bicycles and I have a dog.")
    assert [e["type"] for e in events if e["type"] == "ljos_turn"] == ["ljos_turn"]
    assert stage(signed_in) == "meeting"

    events = say(signed_in, conversation["id"], "That is most of it.")
    last = [e["turn"] for e in events if e["type"] == "ljos_turn"]
    assert [(t["text"], t["handover"]) for t in last] == [
        ("I will keep that.", False),
        (HANDOVER, True),
    ]
    assert stage(signed_in) == "met"
    with user_session(account[0]) as session:
        job = session.scalars(select(Job).where(Job.stage == "chat", Job.status == "queued")).one()
        assert session.scalar(select(Job.run_after <= func.now()).where(Job.id == job.id))

    # Said once: a later resting point brings no second handover.
    events = say(signed_in, conversation["id"], "And I like the sea.")
    assert [e["turn"]["handover"] for e in events if e["type"] == "ljos_turn"] == [False]
    read = signed_in.get(f"{API}/conversations/{conversation['id']}").json()
    assert [t["handover"] for t in read["turns"]].count(True) == 1

    # Nothing Ljós said, his scripts included, becomes a segment (rule 13).
    run_pipeline(providers)
    with user_session(account[0]) as session:
        texts = set(session.scalars(select(Segment.text)))
    assert texts == {
        "I repair bicycles and I have a dog.",
        "That is most of it.",
        "And I like the sea.",
    }


def test_ending_the_first_meeting_hands_over_what_was_said(
    signed_in: TestClient, providers: Providers
) -> None:
    conversation = meet(signed_in)
    say(signed_in, conversation["id"], "I repair bicycles.")
    ended = signed_in.post(f"{API}/conversations/{conversation['id']}/end").json()
    assert ended["turns"][-1]["text"] == HANDOVER and ended["turns"][-1]["handover"] is True
    assert stage(signed_in) == "met"
    # Having met, a new conversation has no introduction, whatever is asked for.
    assert meet(signed_in)["turns"] == []


def test_a_first_meeting_in_which_nothing_was_said_leaves_him_still_to_be_met(
    signed_in: TestClient,
) -> None:
    conversation = meet(signed_in)
    ended = signed_in.post(f"{API}/conversations/{conversation['id']}/end").json()
    assert [t["text"] for t in ended["turns"]] == [OPENING]
    assert stage(signed_in) == "new"
    again = meet(signed_in)
    assert again["id"] != conversation["id"]
    assert [t["text"] for t in again["turns"]] == [OPENING]


def test_a_hard_first_meeting_ends_without_talk_of_the_map(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    conversation = meet(signed_in)
    events = say(signed_in, conversation["id"], "I am falling apart tonight.")
    assert events[-1]["turn"]["script"] == "distress"
    ended = signed_in.post(f"{API}/conversations/{conversation['id']}/end").json()
    assert not any(turn["handover"] for turn in ended["turns"])
    with user_session(account[0]) as session:
        assert session.scalars(select(CompanionState.onboarding_stage)).one() == "met"


def test_the_question_check_reads_the_text_and_not_the_models_word() -> None:
    from atlas.companion.handles import Handles

    closed = guard.Limits(may_ask=False)
    asked = answer("What do you do on a free day?")
    assert guard.check(asked, Handles(), "A line.", closed) == [guard.QUESTION_LIMIT]
    assert isinstance(guard.check(asked, Handles(), "A line.", guard.Limits()), guard.Reply)
    assert isinstance(guard.check(answer("I see."), Handles(), "A line.", closed), guard.Reply)
