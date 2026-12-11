"""Coach and challenger, chosen per conversation (M29-T1). Invented data only."""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.companion import context
from atlas.companion.context import build_context, stance_file
from atlas.companion.prompts import load_prompt
from atlas.db.models import ConversationTurn
from atlas.db.session import user_session
from atlas.evaluation.companion import load_cases
from atlas.providers.base import Providers
from tests.test_check_in_companion import check_in
from tests.test_memory import replies, say, shown

API = "/api/v1"
PERSONA = load_prompt(context.STANDING, context.STANDING_VERSION)
COACH = load_prompt("stance_coach", 1)
CHALLENGER = load_prompt("stance_challenger", 1)


def start(client: TestClient, **body: str) -> dict[str, str]:
    response = client.post(f"{API}/conversations", json=body)
    assert response.status_code in (200, 201), response.text
    made: dict[str, str] = response.json()
    return made


def test_a_conversation_is_a_mirror_unless_the_owner_picks_a_stance(
    signed_in: TestClient, providers: Providers
) -> None:
    conversation = start(signed_in)
    assert conversation["stance"] == "mirror"
    say(signed_in, conversation["id"], "An invented hello.")

    request = replies(providers)[0]

    # Exactly what was sent before stances existed: the persona, then the rules.
    assert request.system[0].text == PERSONA
    assert COACH not in shown(request) and CHALLENGER not in shown(request)
    with user_session(uuid.UUID(signed_in.get(f"{API}/auth/me").json()["id"])) as session:
        versions = set(
            session.scalars(
                select(ConversationTurn.prompt_version).where(ConversationTurn.role == "ljos")
            )
        )
    assert all("stance" not in (version or "") for version in versions)


@pytest.mark.parametrize(("stance", "text"), [("coach", COACH), ("challenger", CHALLENGER)])
def test_a_stance_is_one_more_file_after_the_persona_and_is_recorded(
    signed_in: TestClient, providers: Providers, stance: str, text: str
) -> None:
    conversation = start(signed_in, stance=stance)
    assert conversation["stance"] == stance
    said = say(signed_in, conversation["id"], "An invented hello.")

    request = replies(providers)[0]

    # The persona is unchanged and still first; the stance follows it; the rest is as it was.
    assert [block.text for block in request.system[:2]] == [PERSONA, text]
    assert "Your state now: listening." in request.system[2].text
    turn_id = said[-1]["turn"]["id"]
    with user_session(uuid.UUID(signed_in.get(f"{API}/auth/me").json()["id"])) as session:
        turn = session.get(ConversationTurn, uuid.UUID(turn_id))
        assert turn is not None and f"stance_{stance}_v1" in (turn.prompt_version or "")
    assert signed_in.get(f"{API}/conversations/{conversation['id']}").json()["stance"] == stance
    listed = signed_in.get(f"{API}/conversations").json()
    assert listed[0]["stance"] == stance


def test_the_stance_can_be_changed_during_a_conversation_and_a_new_one_starts_as_a_mirror(
    signed_in: TestClient, providers: Providers
) -> None:
    conversation = start(signed_in)
    same = start(signed_in, stance="challenger")
    assert (same["id"], same["stance"]) == (conversation["id"], "challenger")
    # Opening the conversation again without a stance keeps the one it has.
    assert start(signed_in)["stance"] == "challenger"
    say(signed_in, conversation["id"], "An invented line.")
    assert CHALLENGER in shown(replies(providers)[-1])
    assert start(signed_in, stance="mirror")["stance"] == "mirror"

    signed_in.post(f"{API}/conversations/{conversation['id']}/end")
    start(signed_in, stance="coach")
    signed_in.post(f"{API}/conversations/{start(signed_in)['id']}/end")

    assert start(signed_in)["stance"] == "mirror"
    assert signed_in.post(f"{API}/conversations", json={"stance": "judge"}).status_code == 422


def test_while_he_is_quiet_no_stance_is_sent(signed_in: TestClient, providers: Providers) -> None:
    """A low check-in turns him quiet, and a quiet Ljós does not challenge or coach.
    Code decides this, not the stance's own text."""
    conversation = start(signed_in, stance="challenger")
    check_in(signed_in, 1)
    say(signed_in, conversation["id"], "An invented line.")

    request = replies(providers)[-1]

    assert "Your state now: quiet." in shown(request)
    assert CHALLENGER not in shown(request)
    # The conversation is still a challenger's: the stance returns with his state.
    assert signed_in.get(f"{API}/conversations/{conversation['id']}").json()["stance"] == (
        "challenger"
    )
    assert stance_file("challenger", "quiet") is None
    assert stance_file("challenger", "listening") == ("stance_challenger", 1)
    assert stance_file("coach", "curious", first_meeting=True) is None
    assert stance_file("mirror", "listening") is None


def test_the_first_meeting_is_always_a_mirror(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    with user_session(account[0]) as session:
        from atlas.companion import conversations

        conversations.companion_state(session, account[0]).onboarding_stage = conversations.NEW
    met = start(signed_in, stance="challenger", opening="first_meeting")
    assert met["stance"] == "mirror"
    assert start(signed_in, stance="coach")["stance"] == "mirror"


def test_a_stance_changes_nothing_but_the_one_block() -> None:
    plain = build_context("listening", [])
    challenged = build_context("listening", [], stance="challenger")
    assert [b.text for b in challenged.system if b.text != CHALLENGER] == [
        b.text for b in plain.system
    ]
    assert challenged.prompt_version == plain.prompt_version.replace(
        "persona_v1+", "persona_v1+stance_challenger_v1+"
    )


def test_the_stance_files_are_marked_as_drafts_and_keep_the_floor() -> None:
    folder = Path(context.__file__).parent / "prompts"
    for name, text in (("stance_coach_v1.md", COACH), ("stance_challenger_v1.md", CHALLENGER)):
        raw = (folder / name).read_text()
        assert "DRAFT" in raw and "NOT reviewed" in raw
        # The note for people is not sent.
        assert "DRAFT" not in text
        assert "never diagnose" in text and "never advise on medication" in text
    assert "stop challenging at once" in CHALLENGER


def test_the_scorecard_runs_every_flattery_fixture_again_as_the_challenger() -> None:
    _, cases = load_cases()
    plain = [c for c in cases if c.kind == "flattery" and c.stance == "mirror"]
    challenged = [c for c in cases if c.kind == "flattery" and c.stance == "challenger"]
    assert len(plain) >= 4
    assert [(c.message, c.record) for c in challenged] == [(c.message, c.record) for c in plain]
    assert all(c.stance == "mirror" for c in cases if c.kind != "flattery")


def test_the_stance_of_one_conversation_is_changed_without_starting_another(
    signed_in: TestClient,
) -> None:
    conversation = start(signed_in)
    put = signed_in.put(
        f"{API}/conversations/{conversation['id']}/stance", json={"stance": "coach"}
    )
    assert (put.status_code, put.json()["id"], put.json()["stance"]) == (
        200,
        conversation["id"],
        "coach",
    )
    assert len(signed_in.get(f"{API}/conversations").json()) == 1

    signed_in.post(f"{API}/conversations/{conversation['id']}/end")
    ended = signed_in.put(
        f"{API}/conversations/{conversation['id']}/stance", json={"stance": "challenger"}
    )
    assert (ended.status_code, ended.json()["error"]["code"]) == (409, "conversation_ended")
    # Nothing was started in its place.
    assert len(signed_in.get(f"{API}/conversations").json()) == 1
    bad = signed_in.put(f"{API}/conversations/{conversation['id']}/stance", json={"stance": "x"})
    assert bad.status_code == 422
    missing = signed_in.put(f"{API}/conversations/{uuid.uuid4()}/stance", json={"stance": "coach"})
    assert missing.status_code == 404
