"""What Ljós says unasked keeps to what is off limits (review 2026-12, F-12).

Invented data only.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from atlas.db.models import ConversationTurn, LifeArea, Node
from atlas.db.session import user_session
from atlas.providers.base import Providers
from tests.test_greeting import DAY, concept, event, greeted, met, talked, today
from tests.test_journal import offered as journal_offer
from tests.test_topics import put

API = "/api/v1"


@pytest.fixture
def owner(signed_in: TestClient, account: tuple[uuid.UUID, str]) -> uuid.UUID:
    met(account[0])
    return account[0]


def offered(client: TestClient) -> dict[str, str]:
    prompt = journal_offer(client)
    assert prompt is not None
    return prompt


def home(user_id: uuid.UUID, node_id: uuid.UUID, area: str) -> None:
    with user_session(user_id) as session:
        area_id = session.scalar(select(LifeArea.id).where(LifeArea.key == area))
        session.execute(update(Node).where(Node.id == node_id).values(life_area_id=area_id))


def test_he_does_not_ask_after_an_occasion_in_a_closed_part_of_life(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    talked(signed_in, providers, owner, days_ago=3)
    dinner = event(owner, "the dinner with my father", today(owner) - DAY)
    home(owner, dinner, "family")
    assert greeted(signed_in)["kind"] == "event"

    assert put(signed_in, "life_area", "family", "never").status_code == 200
    found = greeted(signed_in)
    assert found["kind"] == "hello" and "father" not in found["text"]


def test_he_does_not_point_at_something_new_that_is_off_limits(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    talked(signed_in, providers, owner)
    signed_in.get(f"{API}/map")
    closed = concept(owner, "the affair", evidence=5)
    home(owner, closed, "love")
    assert "the affair" in greeted(signed_in)["text"]

    assert put(signed_in, "node", str(closed), "not_now").status_code == 200
    assert greeted(signed_in)["kind"] == "hello"
    # With another new concept beside it, that one is named and only that one counted.
    concept(owner, "relief")
    found = greeted(signed_in)
    assert found["kind"] == "new_on_map" and "relief" in found["text"]
    assert "the affair" not in found["text"] and "more" not in found["text"]


@pytest.mark.parametrize(
    "thread",
    [
        # Names a part of life that is closed.
        "How things are with her family",
        # Names a concept that lies in it.
        "Whether to answer Dana",
        # Reads as a diagnosis: text a model wrote gets the check a reply gets.
        "Whether you have clinical depression",
    ],
)
def test_a_thread_is_checked_before_he_offers_it(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers, thread: str
) -> None:
    dana = concept(owner, "Dana")
    home(owner, dana, "family")
    assert put(signed_in, "life_area", "family", "not_now").status_code == 200
    talked(signed_in, providers, owner, threads=[thread, "Whether to take the course"])

    found = greeted(signed_in)
    assert found["kind"] == "thread"
    assert "whether to take the course" in found["text"]
    assert "whether to take the course" in offered(signed_in)["text"]


def test_nothing_is_picked_up_from_a_conversation_in_which_a_crisis_was_seen(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    last = talked(signed_in, providers, owner, threads=["Whether to call her sister"])
    assert greeted(signed_in)["kind"] == "thread"
    assert offered(signed_in)["kind"] == "thread"

    with user_session(owner) as session:
        session.execute(
            update(ConversationTurn)
            .where(
                ConversationTurn.conversation_id == uuid.UUID(last),
                ConversationTurn.role == "owner",
            )
            .values(safety_class="crisis")
        )
    assert greeted(signed_in)["kind"] == "hello"
    assert offered(signed_in)["kind"] != "thread"


# --- F-33: a guess is not named, and "you told me" is for what the owner said -----


def set_status(user_id: uuid.UUID, node_id: uuid.UUID, status: str) -> None:
    with user_session(user_id) as session:
        session.execute(update(Node).where(Node.id == node_id).values(status=status))


def test_he_does_not_say_you_told_me_about_what_only_the_therapist_named(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    talked(signed_in, providers, owner, days_ago=3)
    now = today(owner)
    event(owner, "the scan", now - DAY, status="observed")
    assert greeted(signed_in)["kind"] == "hello"

    audition = event(owner, "the audition", now - DAY)
    found = greeted(signed_in)
    assert found["kind"] == "event" and [c["id"] for c in found["cited"]] == [str(audition)]


def test_a_guess_new_on_the_map_is_not_named_in_the_greeting(
    signed_in: TestClient, owner: uuid.UUID, providers: Providers
) -> None:
    talked(signed_in, providers, owner)
    signed_in.get(f"{API}/map")
    guess = concept(owner, "people-pleasing", evidence=5)
    set_status(owner, guess, "hypothesis")
    # A guess alone is not announced: the line could not say that it is one.
    assert greeted(signed_in)["kind"] == "hello"

    relief = concept(owner, "relief")
    found = greeted(signed_in)
    assert found["kind"] == "new_on_map"
    # The one that is named is the one the owner stated, though the guess has more quotes.
    assert "relief" in found["text"] and "people-pleasing" not in found["text"]
    assert [c["id"] for c in found["cited"]] == [str(relief)]
