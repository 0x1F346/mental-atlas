"""The limits on what Ljós asks of his own accord, enforced in code (M15-T4, plan v2
section 8.5): one atlas question in a reply, none in quiet state, none for a subject
under "not now", none two replies running. One test or more to a limit. Invented data."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.companion import guard, topics
from atlas.companion.context import RAISED_LINE, build_context
from atlas.companion.handles import EDGE, NODE, QUESTION, STATEMENT, Handles
from atlas.companion.reply import SAFE_LISTENING_TEXT
from atlas.companion.session import companion_session
from atlas.db.models import ConversationTurn, Edge, Evidence, Node
from atlas.db.session import user_session
from atlas.providers.base import ConversationRequest, Providers
from tests.test_curiosity import OWNER_LINE, asking, block_of, curious, queue
from tests.test_memory import answer, handle_of, model_of, replies, say, seeded, shown
from tests.test_topics import put

__all__ = ["seeded"]

API = "/api/v1"
ASKED_CODES = [guard.UNKNOWN_ASKED]


def offered() -> tuple[Handles, uuid.UUID]:
    handles = Handles()
    candidate = uuid.uuid4()
    handles.handle(QUESTION, candidate)
    return handles, candidate


def stored_questions(user_id: uuid.UUID) -> list[str | None]:
    with user_session(user_id) as session:
        return list(
            session.scalars(
                select(ConversationTurn.question)
                .where(ConversationTurn.role == "ljos")
                .order_by(ConversationTurn.created_at, ConversationTurn.idx)
            )
        )


# --- A question from the queue is a new subject, by code ----------------------------


def test_a_question_from_the_queue_is_a_new_subject_whatever_the_model_marked() -> None:
    handles, candidate = offered()
    checked = guard.check(
        answer("Who is around you these days?", question="follow", asked="Q1"), handles, ""
    )
    assert isinstance(checked, guard.Reply)
    assert checked.question == guard.NEW_TOPIC and checked.asked is not None
    assert checked.asked.id == candidate
    # Without the mark the same words stay the follow-up the model said they were.
    plain = guard.check(answer("Who is around you these days?", question="follow"), handles, "")
    assert isinstance(plain, guard.Reply) and plain.question == guard.FOLLOW


def test_it_is_stored_as_a_new_subject_so_the_next_reply_is_held_to_it(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    model_of(providers).script = [
        answer("Who is around you these days?", question="follow", asked="Q1")
    ]
    say(signed_in, curious(signed_in), OWNER_LINE)
    assert stored_questions(seeded) == [guard.NEW_TOPIC]


# --- One atlas question in a reply ---------------------------------------------------


def test_one_question_in_a_reply_and_one_candidate() -> None:
    handles, _ = offered()
    handles.handle(QUESTION, uuid.uuid4())
    two = answer(
        "Who is around you? And what do you do with your evenings?",
        question="new_topic",
        asked="Q1",
    )
    assert guard.check(two, handles, "") == [guard.MANY_QUESTIONS]
    # `asked` names one candidate; two handles in it name none.
    both = answer("Who is around you these days?", question="new_topic", asked="Q1, Q2")
    assert guard.check(both, handles, "") == [guard.UNKNOWN_ASKED]


def test_a_reply_with_two_questions_is_never_said_and_takes_nothing_from_the_queue(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    two = asking("Q1", "Who is around you? And what are your evenings like?")
    model_of(providers).script = [two, two]
    before = [row.topic_key for row in queue(seeded)]
    events = say(signed_in, curious(signed_in), OWNER_LINE)
    assert events[-1]["turn"]["text"] == SAFE_LISTENING_TEXT and "asked" not in events[-1]["turn"]
    assert [row.topic_key for row in queue(seeded)] == before and queue(seeded, "asked") == []


# --- None in quiet state ------------------------------------------------------------


@pytest.mark.parametrize("marked", ["follow", "new_topic"])
def test_in_quiet_state_a_question_from_the_queue_is_refused(marked: str) -> None:
    handles, _ = offered()
    data = answer("Who is around you these days?", question=marked, asked="Q1")
    assert guard.check(data, handles, "", guard.Limits(quiet=True)) == [guard.QUIET_QUESTION]
    assert guard.QUIET_QUESTION in guard.LISTENING_CODES


def test_in_quiet_state_he_is_not_offered_the_queue_and_cannot_ask_from_it(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    model_of(providers).script = [asking("Q1"), asking("Q1")]
    started = signed_in.post(f"{API}/conversations", json={"state": "quiet"}).json()["id"]
    events = say(signed_in, started, OWNER_LINE)
    assert all(block_of(request) == [] for request in replies(providers))
    assert events[-1]["turn"]["text"] == SAFE_LISTENING_TEXT
    assert queue(seeded, "asked") == []


def test_a_conversation_that_turns_quiet_stops_offering_the_queue(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    model_of(providers).script = [
        answer("I am here.", proposed_state="quiet"),
        answer("I am here."),
    ]
    conversation = curious(signed_in)
    say(signed_in, conversation, OWNER_LINE)
    say(signed_in, conversation, OWNER_LINE)
    first, second = replies(providers)
    assert len(block_of(first)) == 2 and block_of(second) == []


# --- None two replies running --------------------------------------------------------


def test_after_he_raised_a_subject_the_next_reply_is_not_offered_the_queue(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    again = answer("And what do you do with your evenings?", question="new_topic")
    model_of(providers).script = [
        # Marked as a follow-up by the model; code knows it came from the queue.
        answer("Who is around you these days?", question="follow", asked="Q1"),
        again,
        again,
        answer("That sounds steady."),
    ]
    conversation = curious(signed_in)
    say(signed_in, conversation, OWNER_LINE)
    events = say(signed_in, conversation, "A few people from the choir, mostly.")
    held = replies(providers)[1]
    assert block_of(held) == [] and RAISED_LINE in shown(held)
    # A second new subject is refused, twice, and the fixed line only listens.
    assert events[-1]["turn"]["text"] == SAFE_LISTENING_TEXT
    # The fixed line raised nothing, so the reply after it may use the queue again.
    say(signed_in, conversation, "We sing on Thursdays.")
    free = replies(providers)[-1]
    assert len(block_of(free)) == 2 and RAISED_LINE not in shown(free)
    assert stored_questions(seeded) == [guard.NEW_TOPIC, None, None]


def test_asking_from_the_queue_twice_running_is_refused() -> None:
    handles, _ = offered()
    data = answer("Who is around you these days?", question="follow", asked="Q1")
    limits = guard.Limits(raised_new_topic=True)
    assert guard.check(data, handles, "", limits) == [guard.SECOND_NEW_TOPIC]
    assert not limits.may_raise


# --- None past what the conversation allows -------------------------------------------


def test_with_no_question_left_the_queue_is_not_offered_and_asking_is_refused(
    seeded: uuid.UUID,
) -> None:
    limits = guard.Limits(may_ask=False)
    assert not limits.may_raise and guard.Limits().may_raise
    with companion_session(seeded) as session:
        free = build_context("curious", [], session=session)
        held = build_context("curious", [], session=session, may_raise=False)
    assert any(part.text.startswith("Curiosity.") for part in free.system)
    assert not any(part.text.startswith("Curiosity.") for part in held.system)
    assert "curiosity" in free.prompt_version and "curiosity" not in held.prompt_version
    data = answer("Who is around you these days?", question="new_topic", asked="Q1")
    assert guard.check(data, free.handles, "", limits) == [guard.QUESTION_LIMIT]


# --- None for a subject under "not now" ---------------------------------------------


def father_asked(marked: str) -> Any:
    def reply(request: ConversationRequest) -> dict[str, Any]:
        return answer(
            "I wonder how things are with your father these days?",
            [handle_of(request, "father (person")],
            question=marked,
        )

    return reply


@pytest.mark.parametrize(
    ("scope", "target"),
    [("life_area", "family"), ("topic_key", "family.around"), ("node", "father")],
)
def test_he_may_not_raise_a_subject_that_rests_on_something_off_limits(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers, scope: str, target: str
) -> None:
    if scope == "node":
        with user_session(seeded) as session:
            target = str(session.scalars(select(Node.id).where(Node.name == "my father")).one())
    assert put(signed_in, scope, target, "not_now").status_code == 200
    model_of(providers).handlers["reply"] = father_asked("new_topic")
    conversation = curious(signed_in)
    events = say(signed_in, conversation, OWNER_LINE)
    assert events[-1]["turn"]["text"] == SAFE_LISTENING_TEXT
    assert len(replies(providers)) == 2
    assert guard.OFF_LIMITS in replies(providers)[1].messages[-1].text
    # He still follows the owner there: the same words as a follow-up are said.
    model_of(providers).handlers["reply"] = father_asked("follow")
    events = say(signed_in, conversation, "My father rang this morning, out of nowhere.")
    assert events[-1]["turn"]["text"].startswith("I wonder how things are")
    assert [c["label"] for c in events[-1]["turn"]["cited"]] == ["my father"]


def test_with_nothing_off_limits_the_same_question_is_allowed(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    model_of(providers).handlers["reply"] = father_asked("new_topic")
    events = say(signed_in, curious(signed_in), OWNER_LINE)
    assert events[-1]["turn"]["text"].startswith("I wonder how things are")


def test_a_relationship_and_a_quote_are_closed_with_the_concept_they_touch(
    signed_in: TestClient, seeded: uuid.UUID
) -> None:
    with user_session(seeded) as session:
        father = session.scalars(select(Node).where(Node.name == "my father")).one()
        dana = session.scalars(select(Node).where(Node.name == "Dana")).one()
        edges = session.scalars(select(Edge)).all()
        touching = [e for e in edges if father.id in (e.from_node_id, e.to_node_id)]
        apart = [e for e in edges if father.id not in (e.from_node_id, e.to_node_id)]
        quotes = session.scalars(
            select(Evidence.statement_id).where(
                Evidence.target_kind == "node", Evidence.target_id == father.id
            )
        ).all()
        other = session.scalars(
            select(Evidence.statement_id).where(
                Evidence.target_kind == "node", Evidence.target_id == dana.id
            )
        ).all()
        father_id, dana_id = father.id, dana.id
        touching_ids, apart_ids = [e.id for e in touching], [e.id for e in apart]
    assert quotes and other and apart_ids
    handles = Handles()
    for node_id in (father_id, dana_id):
        handles.handle(NODE, node_id)
    for edge_id in (*touching_ids, *apart_ids):
        handles.handle(EDGE, edge_id)
    for statement_id in (*quotes, *other):
        handles.handle(STATEMENT, statement_id)
    items = list(handles.by_handle.values())
    with companion_session(seeded) as session:
        assert topics.closed_items(session, items) == frozenset()
    put(signed_in, "node", str(father_id), "never")
    with companion_session(seeded) as session:
        closed = topics.closed_items(session, items)
    assert father_id in closed and dana_id not in closed
    assert set(touching_ids) <= closed and not closed.intersection(apart_ids)
    assert set(quotes) <= closed
    # A quote that is evidence only for something else stays open.
    assert not closed.intersection(set(other) - set(quotes))


def test_a_welcome_subject_closes_nothing(signed_in: TestClient, seeded: uuid.UUID) -> None:
    put(signed_in, "life_area", "family", "welcome")
    with user_session(seeded) as session:
        father = session.scalars(select(Node.id).where(Node.name == "my father")).one()
    handles = Handles()
    handles.handle(NODE, father)
    with companion_session(seeded) as session:
        assert topics.closed_items(session, handles.by_handle.values()) == frozenset()
