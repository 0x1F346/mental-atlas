"""The return greeting (M12-T5, plan v2 section 8.9). Invented data only."""

import datetime
import json
import re
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update

from atlas.companion import greeting, guard
from atlas.companion.session import companion_session
from atlas.db.models import (
    CompanionState,
    Conversation,
    ConversationTurn,
    Node,
)
from atlas.db.session import user_session
from atlas.domain.text import normalize_name
from atlas.providers.base import ConversationRequest, Providers
from atlas.providers.fakes import ScriptedConversationModel

API = "/api/v1"
DAY = datetime.timedelta(days=1)


def model_of(providers: Providers) -> ScriptedConversationModel:
    assert isinstance(providers.conversation, ScriptedConversationModel)
    return providers.conversation


def replies(providers: Providers) -> list[ConversationRequest]:
    return [r for r in model_of(providers).requests if r.purpose == "reply"]


def say(client: TestClient, conversation_id: str, words: str) -> dict[str, Any]:
    sent = client.post(f"{API}/conversations/{conversation_id}/turns", json={"text": words})
    assert sent.status_code == 200, sent.text
    last: dict[str, Any] = json.loads(sent.text.splitlines()[-1])
    return last


def met(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        session.add(CompanionState(user_id=user_id, onboarding_stage="met"))


def talked(
    client: TestClient,
    providers: Providers,
    user_id: uuid.UUID,
    *,
    days_ago: float = 1,
    threads: list[str] | None = None,
) -> str:
    """An ended conversation, moved into the past, with these open threads."""
    conversation = str(client.post(f"{API}/conversations", json={}).json()["id"])
    say(client, conversation, "An invented line about the week.")
    client.post(f"{API}/conversations/{conversation}/end")
    back = datetime.timedelta(days=days_ago)
    with user_session(user_id) as session:
        session.execute(
            update(Conversation)
            .where(Conversation.id == uuid.UUID(conversation))
            .values(
                started_at=Conversation.started_at - back,
                ended_at=Conversation.ended_at - back,
                summary="They talked about an invented week.",
                open_threads=threads or [],
            )
        )
        session.execute(
            update(ConversationTurn)
            .where(ConversationTurn.conversation_id == uuid.UUID(conversation))
            .values(created_at=ConversationTurn.created_at - back)
        )
    return conversation


def event(
    user_id: uuid.UUID,
    name: str,
    when: datetime.date,
    *,
    occurrence: str = "planned",
    precision: str = "day",
    status: str = "stated",
) -> uuid.UUID:
    with user_session(user_id) as session:
        node = Node(
            user_id=user_id,
            type="event",
            name=name,
            normalized_name=normalize_name(name),
            status=status,
            schema_version=1,
            attributes={
                "when": when.isoformat(), "precision": precision, "occurrence": occurrence
            },
        )  # fmt: skip
        session.add(node)
        session.flush()
        return node.id


def concept(user_id: uuid.UUID, name: str, evidence: int = 1) -> uuid.UUID:
    with user_session(user_id) as session:
        node = Node(
            user_id=user_id, type="feeling", name=name, normalized_name=normalize_name(name),
            status="stated", schema_version=1, evidence_count=evidence,
        )  # fmt: skip
        session.add(node)
        session.flush()
        return node.id


def today(user_id: uuid.UUID) -> datetime.date:
    with user_session(user_id) as session:
        now = session.scalar(select(func.now()))
    assert isinstance(now, datetime.datetime)
    return now.date()


def greeted(client: TestClient) -> dict[str, Any]:
    found: dict[str, Any] = client.get(f"{API}/home").json()["greeting"]
    assert found == client.get(f"{API}/companion").json()["greeting"]
    return found


@pytest.fixture
def owner(signed_in: TestClient, account: tuple[uuid.UUID, str]) -> uuid.UUID:
    met(account[0])
    return account[0]


def test_before_they_have_met_there_is_no_greeting(signed_in: TestClient) -> None:
    assert signed_in.get(f"{API}/home").json()["greeting"] is None
    assert signed_in.get(f"{API}/companion").json()["greeting"] is None


def test_with_nothing_to_go_on_he_says_a_plain_hello(
    signed_in: TestClient, owner: uuid.UUID
) -> None:
    assert greeted(signed_in) == {
        "kind": "hello", "text": "Good to see you.", "cited": [], "choice": False
    }  # fmt: skip


def test_something_the_owner_was_about_to_do_and_is_now_past_comes_first(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    talked(signed_in, providers, owner, days_ago=3, threads=["Whether to call her sister"])
    now = today(owner)
    audition = event(owner, "the audition", now - DAY)
    # Not these: still to come, already known as happened, before the last talk, only
    # roughly dated, or a guess nobody stated.
    event(owner, "the move", now + DAY)
    event(owner, "the dinner", now - DAY, occurrence="happened")
    event(owner, "the exam", now - 9 * DAY)
    event(owner, "the trip", now - DAY, precision="month")
    event(owner, "the row", now - DAY, status="hypothesis")
    concept(owner, "dread")

    found = greeted(signed_in)
    assert found["kind"] == "event"
    assert found["text"] == "Good to see you. You told me about the audition. How did it go?"
    assert [(c["kind"], c["id"], c["label"]) for c in found["cited"]] == [
        ("node", str(audition), "the audition")
    ]

    # Deleted, it is gone from the greeting at once (rule 19) and the next fact is used.
    with user_session(owner) as session:
        session.execute(update(Node).where(Node.id == audition).values(deleted_at=func.now()))
    assert greeted(signed_in)["kind"] == "thread"


def test_an_open_thread_from_last_time_comes_second(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    last = talked(signed_in, providers, owner, threads=["  ", "Whether to call her sister."])
    signed_in.get(f"{API}/map")
    concept(owner, "dread")
    found = greeted(signed_in)
    assert found["kind"] == "thread" and found["cited"] == []
    assert found["text"] == (
        "Good to see you. Last time we left something open: whether to call her sister. "
        "Want to pick it up?"
    )
    assert last


@pytest.mark.parametrize(
    "thread",
    ["Telling their therapist about the dream", "What they would say", "What the person decided"],
)
def test_an_open_thread_written_about_the_owner_is_not_said_to_them(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers, thread: str
) -> None:
    talked(signed_in, providers, owner, threads=[thread, "Telling your therapist about the dream"])
    assert greeted(signed_in)["text"] == (
        "Good to see you. Last time we left something open: telling your therapist about "
        "the dream. Want to pick it up?"
    )
    talked(signed_in, providers, owner, days_ago=0.5, threads=[thread])
    assert greeted(signed_in)["kind"] == "hello"


def test_something_new_on_the_map_since_they_last_looked_comes_third(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    talked(signed_in, providers, owner)
    concept(owner, "old news")
    # Never having opened the map, there is no "since you last looked".
    assert greeted(signed_in)["kind"] == "hello"
    signed_in.get(f"{API}/map")
    assert greeted(signed_in)["kind"] == "hello"

    dread = concept(owner, "dread", evidence=3)
    concept(owner, "relief")
    found = greeted(signed_in)
    assert found["kind"] == "new_on_map"
    assert found["text"] == (
        "Good to see you. There is more in your atlas since you last looked: dread and 1 more."
    )
    assert [c["id"] for c in found["cited"]] == [str(dread)]
    # Having looked, it is no longer new.
    signed_in.get(f"{API}/map")
    assert greeted(signed_in)["kind"] == "hello"


def test_after_a_long_gap_he_offers_a_choice_and_never_says_how_long(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    talked(signed_in, providers, owner, days_ago=40, threads=["Whether to call her sister"])
    found = greeted(signed_in)
    assert found == {
        "kind": "choice",
        "text": "Good to see you. Want to catch up, or pick up where we left off?",
        "cited": [],
        "choice": True,
    }
    # Nothing in the document measures the time away (rule 17).
    home = json.dumps(signed_in.get(f"{API}/home").json())
    assert not re.search(r"\d+ ?(day|week|month)|40|last_seen|away|gap", home)


def test_no_greeting_line_reproaches_or_counts() -> None:
    lines = [
        greeting.HELLO_LINE, greeting.CHOICE_LINE, greeting.CATCH_UP_LINE,
        greeting.EVENT_LINE.format(name="the audition"),
        greeting.THREAD_LINE.format(thread="whether to call her sister"),
        greeting.NEW_ONE_LINE.format(name="dread"),
        greeting.NEW_MANY_LINE.format(name="dread", more="some"),
    ]  # fmt: skip
    assert [line for line in lines if guard.reproaches(line)] == []


def test_a_thread_that_would_reproach_is_not_used(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    talked(signed_in, providers, owner, threads=["Why it has been so long since they wrote"])
    assert greeted(signed_in)["kind"] == "hello"


def test_a_greeting_that_asks_opens_the_conversation_as_his_first_turn(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    talked(signed_in, providers, owner, days_ago=3)
    audition = event(owner, "the audition", today(owner) - DAY)
    started = signed_in.post(f"{API}/conversations", json={"opening": "greeting"}).json()
    opened = started["turns"]
    assert [(t["role"], t["text"]) for t in opened] == [
        ("ljos", "Good to see you. You told me about the audition. How did it go?")
    ]
    assert [c["id"] for c in opened[0]["cited"]] == [str(audition)]
    with user_session(owner) as session:
        stored = session.scalars(
            select(ConversationTurn).where(ConversationTurn.id == uuid.UUID(opened[0]["id"]))
        ).one()
        # Fixed words: no model wrote them, and they are never a segment (rule 13).
        assert (stored.prompt_version, stored.model, stored.segment_id) == (
            "greeting_v1", None, None,
        )  # fmt: skip

    # The reply to the owner's answer is told what he asked.
    say(signed_in, started["id"], "It went well.")
    assert "You told me about the audition. How did it go?" in replies(providers)[-1].system[1].text


def test_a_greeting_that_asks_nothing_is_not_stored_as_a_turn(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    assert (
        signed_in.post(f"{API}/conversations", json={"opening": "greeting"}).json()["turns"] == []
    )
    signed_in.post(f"{API}/conversations", json={})
    talked(signed_in, providers, owner)
    signed_in.get(f"{API}/map")
    concept(owner, "dread")
    assert greeted(signed_in)["kind"] == "new_on_map"
    assert (
        signed_in.post(f"{API}/conversations", json={"opening": "greeting"}).json()["turns"] == []
    )


def test_after_a_long_gap_the_owner_picks_how_the_conversation_opens(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    talked(signed_in, providers, owner, days_ago=40, threads=["Whether to call her sister"])
    caught = signed_in.post(f"{API}/conversations", json={"opening": "catch_up"}).json()
    assert [t["text"] for t in caught["turns"]] == [greeting.CATCH_UP_LINE]
    signed_in.post(f"{API}/conversations/{caught['id']}/end")

    # That conversation had no owner turn, so the gap still stands.
    picked = signed_in.post(f"{API}/conversations", json={"opening": "pick_up"}).json()
    assert picked["id"] != caught["id"]
    assert [t["text"] for t in picked["turns"]] == [
        "Good to see you. Last time we left something open: whether to call her sister. "
        "Want to pick it up?"
    ]


def test_catching_up_is_offered_only_after_a_long_gap(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    talked(signed_in, providers, owner, days_ago=2)
    assert (
        signed_in.post(f"{API}/conversations", json={"opening": "catch_up"}).json()["turns"] == []
    )


def test_the_first_meeting_is_not_preceded_by_a_greeting(signed_in: TestClient) -> None:
    started = signed_in.post(f"{API}/conversations", json={"opening": "first_meeting"}).json()
    assert len(started["turns"]) == 1 and started["first_meeting"] is True


def test_the_greeting_is_read_with_the_companions_permissions(
    owner: uuid.UUID, providers: Providers
) -> None:
    concept(owner, "dread")
    with companion_session(owner) as session:
        assert greeting.build(session).kind == "hello"
        assert session.execute(text("SELECT current_user")).scalar_one() == "atlas_companion"


@pytest.mark.parametrize(
    "line",
    [
        "It has been a while. Where have you been?",
        "Long time no see.",
        "Finally, you are back.",
        "I missed you. It has been three weeks.",
        "You have been away for 21 days.",
        "I was waiting for you.",
        "Hello, stranger.",
        "You haven't talked to me in ages.",
        "That is a 12 day streak broken.",
    ],
)
def test_the_reproach_check_catches(line: str) -> None:
    assert guard.reproaches(line)
