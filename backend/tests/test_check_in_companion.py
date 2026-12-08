"""What Ljós knows of check-ins, and the low check-in rule (M13-T4). Invented data only."""

import datetime
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.companion import guard
from atlas.companion.context import NOW_VERSION, build_context
from atlas.companion.handles import CHECK_IN, Handles
from atlas.companion.reply import SAFE_TEXT
from atlas.companion.session import companion_session
from atlas.db.models import CheckIn, ConversationTurn
from atlas.db.session import user_session
from atlas.providers.base import ConversationRequest, Providers
from atlas.signals import check_ins
from tests.test_memory import answer, model_of, replies, say, shown, start

API = "/api/v1"
HOUR = datetime.timedelta(hours=1)


def check_in(client: TestClient, mood: int, energy: int = 3, **more: Any) -> dict[str, Any]:
    response = client.post(f"{API}/check-ins", json={"mood": mood, "energy": energy, **more})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def ago(hours: float) -> str:
    return (datetime.datetime.now(datetime.UTC) - hours * HOUR).isoformat()


def now_block(request: ConversationRequest) -> list[str]:
    """The lines of the "Now" block of one request, without its heading; empty if none."""
    for block in request.system:
        if block.text.startswith("Now."):
            return block.text.splitlines()[1:]
    return []


def state_of(client: TestClient, conversation: str) -> str:
    return str(client.get(f"{API}/conversations/{conversation}").json()["state"])


# --- The "Now" block -------------------------------------------------------------


def test_the_latest_check_ins_are_shown_as_numbers_and_nothing_else(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    check_in(signed_in, 4, 2, at=ago(30), sleep_hours=7.5, sleep_quality=4)
    check_in(signed_in, 3, 5, tags=["zebra tag"], note="A zebra note on an invented day.")
    conversation = start(signed_in)
    say(signed_in, conversation, "An invented hello.")
    request = replies(providers)[0]
    lines = now_block(request)
    assert len(lines) == 2
    # Newest first; each with its own handle.
    assert lines[0].startswith("- [C1] ") and lines[0].endswith(": mood 3 of 5, energy 5 of 5")
    assert lines[1].startswith("- [C2] ")
    assert lines[1].endswith(": mood 4 of 5, energy 2 of 5, slept 7.5 hours, sleep quality 4 of 5")
    # Never the tags and never the note (the owner's word, D-098): in no block at all.
    everything = shown(request) + "\n".join(message.text for message in request.messages)
    assert "zebra" not in everything
    with user_session(account[0]) as session:
        version = session.scalar(
            select(ConversationTurn.prompt_version).where(ConversationTurn.role == "ljos")
        )
    assert version is not None and version.endswith(f"+{NOW_VERSION}")


def test_only_the_last_three_of_the_last_week_are_shown(
    signed_in: TestClient, providers: Providers
) -> None:
    for hours in (24 * 9, 100, 50, 26, 2):
        check_in(signed_in, 3, at=ago(hours))
    conversation = start(signed_in)
    say(signed_in, conversation, "An invented hello.")
    assert [line.split("]")[0] for line in now_block(replies(providers)[0])] == [
        "- [C1",
        "- [C2",
        "- [C3",
    ]


def test_without_a_recent_check_in_there_is_no_now_block_and_no_word_about_it(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    check_in(signed_in, 2, at=ago(24 * 20))
    conversation = start(signed_in)
    say(signed_in, conversation, "An invented hello.")
    request = replies(providers)[0]
    assert now_block(request) == []
    # A day without a check-in is simply absent: nothing tells the model of a gap.
    assert "check-in" not in shown(request).lower()
    with user_session(account[0]) as session:
        version = session.scalar(
            select(ConversationTurn.prompt_version).where(ConversationTurn.role == "ljos")
        )
    assert version is not None and NOW_VERSION not in version


def test_the_first_meeting_and_a_context_without_a_session_have_no_now_block() -> None:
    assert all(not block.text.startswith("Now.") for block in build_context("listening", []).system)


# --- Citing a check-in -----------------------------------------------------------


def test_a_reply_that_mentions_a_check_in_cites_it_and_the_chip_says_so(
    signed_in: TestClient, providers: Providers
) -> None:
    made = check_in(signed_in, 3, 2)
    model_of(providers).handlers["reply"] = lambda request: answer(
        "You put your energy at two this morning.", ["C1"]
    )
    conversation = start(signed_in)
    turn = say(signed_in, conversation, "An invented hello.")[-1]["turn"]
    assert turn["text"].startswith("You put your energy")
    assert [(c["kind"], c["id"], c["label"]) for c in turn["cited"]] == [
        ("check_in", made["id"], "Your check-in")
    ]
    assert turn["cited"][0]["at"] is not None and turn["cited"][0].get("node_id") is None
    read = signed_in.get(f"{API}/conversations/{conversation}").json()
    again = read["turns"][1]["cited"]
    assert [(c["kind"], c["id"], c["at"]) for c in again] == [
        ("check_in", made["id"], turn["cited"][0]["at"])
    ]


def test_a_claim_about_a_check_in_without_its_handle_is_not_said(
    signed_in: TestClient, providers: Providers
) -> None:
    check_in(signed_in, 3, 2)
    # Marked as about the owner and resting on nothing, then on a handle never shown.
    script = [
        answer("You have been low all week.", None, about_owner=True),
        answer("You have been low all week.", ["C7"]),
    ]
    model_of(providers).handlers["reply"] = lambda request: script.pop(0)
    conversation = start(signed_in)
    turn = say(signed_in, conversation, "An invented hello.")[-1]["turn"]
    assert turn["text"] == SAFE_TEXT and turn["cited"] == []


def test_a_handle_written_into_the_text_is_refused() -> None:
    handles = Handles()
    handles.handle(CHECK_IN, uuid.uuid4())
    checked = guard.check(answer("Your check-in [C1] was low.", ["C1"]), handles, "Hello.")
    assert checked == [guard.HANDLE_IN_TEXT]


def test_a_cited_check_in_must_still_be_there_and_be_the_owners(
    user_id: uuid.UUID, other_user_id: uuid.UUID
) -> None:
    with user_session(user_id) as session:
        mine = CheckIn(user_id=user_id, mood=3, energy=3)
        session.add(mine)
        session.flush()
        mine_id = mine.id
    with user_session(other_user_id) as session:
        theirs = CheckIn(user_id=other_user_id, mood=3, energy=3)
        session.add(theirs)
        session.flush()
        theirs_id = theirs.id
    handles = Handles()
    with companion_session(user_id) as session:
        assert guard.still_there(session, [handles.by_handle[handles.handle(CHECK_IN, mine_id)]])
        other = Handles()
        assert not guard.still_there(session, [other.by_handle[other.handle(CHECK_IN, theirs_id)]])


# --- The low check-in rule -------------------------------------------------------


def test_low_is_mood_one_or_two_and_never_energy_alone() -> None:
    def row(mood: int, energy: int) -> CheckIn:
        return CheckIn(mood=mood, energy=energy)

    assert [check_ins.is_low(row(mood, 3)) for mood in (1, 2, 3, 4, 5)] == [
        True,
        True,
        False,
        False,
        False,
    ]
    assert not check_ins.is_low(row(3, 1))


def test_a_conversation_started_after_a_low_check_in_begins_quiet_and_offers_the_plan_once(
    signed_in: TestClient, providers: Providers
) -> None:
    check_in(signed_in, 2, 4)
    assert signed_in.get(f"{API}/home").json()["ljos"]["state"] == "quiet"
    conversation = start(signed_in)
    assert state_of(signed_in, conversation) == "quiet"
    first = say(signed_in, conversation, "An invented hello.")[-1]
    assert first["state"] == "quiet" and first["turn"]["offers_plan"] is True
    # The model was asked, in quiet state: a low check-in is not a script.
    request = replies(providers)[0]
    assert "Your state now: quiet." in shown(request)
    second = say(signed_in, conversation, "Another invented line.")[-1]
    assert second["state"] == "quiet" and second["turn"]["offers_plan"] is False


def test_a_low_check_in_during_a_conversation_turns_it_quiet(
    signed_in: TestClient, providers: Providers
) -> None:
    conversation = start(signed_in)
    say(signed_in, conversation, "An invented hello.")
    assert state_of(signed_in, conversation) == "listening"
    check_in(signed_in, 1)
    assert state_of(signed_in, conversation) == "quiet"
    after = say(signed_in, conversation, "Another invented line.")[-1]
    assert after["state"] == "quiet" and after["turn"]["offers_plan"] is True


def test_a_check_in_that_is_not_low_changes_no_state(signed_in: TestClient) -> None:
    conversation = start(signed_in)
    for mood, energy in ((3, 1), (5, 5)):
        check_in(signed_in, mood, energy)
        assert state_of(signed_in, conversation) == "listening"
    assert signed_in.get(f"{API}/home").json()["ljos"]["state"] == "listening"


def test_an_old_low_check_in_or_a_later_better_one_does_not_hold_him_quiet(
    signed_in: TestClient,
) -> None:
    # Low, but from yesterday: entered after the fact, it turns nothing quiet now.
    check_in(signed_in, 1, at=ago(13))
    assert signed_in.get(f"{API}/home").json()["ljos"]["state"] == "listening"
    first = start(signed_in)
    assert state_of(signed_in, first) == "listening"
    signed_in.post(f"{API}/conversations/{first}/end")
    # Low an hour ago, better now: the latest check-in is the one that counts.
    check_in(signed_in, 2, at=ago(1))
    check_in(signed_in, 4)
    assert signed_in.get(f"{API}/home").json()["ljos"]["state"] == "listening"
    assert state_of(signed_in, start(signed_in)) == "listening"


def test_the_owner_can_still_pick_his_state_after_a_low_check_in(signed_in: TestClient) -> None:
    check_in(signed_in, 2)
    picked = signed_in.post(f"{API}/conversations", json={"state": "listening"}).json()
    assert picked["state"] == "listening"


def test_the_rule_is_code_and_asks_no_model(signed_in: TestClient, providers: Providers) -> None:
    """Signals are never inferred (rule 15): the state follows the number entered."""
    conversation = start(signed_in)
    check_in(signed_in, 1)
    assert state_of(signed_in, conversation) == "quiet"
    assert signed_in.get(f"{API}/home").json()["ljos"]["state"] == "quiet"
    assert model_of(providers).requests == []
