"""The framework Ljós leans on, picked in Settings (D-152). Invented data only."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.companion import frameworks
from atlas.companion.context import build_context
from atlas.companion.frameworks import Framework
from atlas.companion.prompts import load_prompt
from atlas.companion.session import companion_session
from atlas.db.models import ConversationTurn, UserSettings
from atlas.db.session import user_session
from atlas.providers.base import Providers, ToolCall
from tests.test_check_in_companion import check_in
from tests.test_memory import replies, say, shown
from tests.test_proposed_changes import FIRST, add
from tests.test_stance import COACH, PERSONA, start

API = "/api/v1"
SHARED = load_prompt("framework_shared", 1)
PICKED = [framework for framework in Framework if framework is not Framework.NONE]

type Account = tuple[uuid.UUID, str]


def pick(client: TestClient, framework: str) -> None:
    kept = client.put(f"{API}/settings", json={"companion_framework": framework})
    assert kept.status_code == 200, kept.text
    assert kept.json()["companion_framework"] == framework


def test_there_is_none_until_the_owner_picks_one_and_the_choice_is_theirs_alone(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    assert signed_in.get(f"{API}/settings").json()["companion_framework"] == "none"
    pick(signed_in, "ifs")
    # Another setting leaves it as it is, and it leaves the others.
    assert signed_in.put(f"{API}/settings", json={"music": False}).json() == {
        **signed_in.get(f"{API}/settings").json(),
        "companion_framework": "ifs",
        "music": False,
    }
    refused = signed_in.put(f"{API}/settings", json={"companion_framework": "astrology"})
    assert refused.status_code == 422
    with user_session(other_user_id) as session:
        assert frameworks.chosen(session) is Framework.NONE


@pytest.mark.parametrize("framework", PICKED)
def test_a_framework_follows_the_stance_with_the_rules_they_share(
    signed_in: TestClient, account: Account, providers: Providers, framework: Framework
) -> None:
    pick(signed_in, framework)
    conversation = start(signed_in, stance="coach")
    said = say(signed_in, conversation["id"], "An invented hello.")
    [request] = replies(providers)
    persona, stance, lens, *_ = [block.text for block in request.system]
    assert (persona, stance) == (PERSONA, COACH)
    assert lens == f"{SHARED}\n\n{load_prompt(f'framework_{framework}', 1)}"
    with user_session(account[0]) as session:
        used = session.scalar(
            select(ConversationTurn.prompt_version).where(
                ConversationTurn.id == uuid.UUID(said[-1]["turn"]["id"])
            )
        )
    assert f"+framework_{framework}_v1+" in (used or "")


def test_it_changes_nothing_but_its_own_block(signed_in: TestClient, account: Account) -> None:
    with companion_session(account[0]) as session:
        plain = build_context("listening", [], session=session)
    pick(signed_in, "act")
    with companion_session(account[0]) as session:
        leaning = build_context("listening", [], session=session)
        first = build_context("listening", [], session=session, first_meeting=True)
    lens = frameworks.block(Framework.ACT)
    assert [b.text for b in leaning.system if b.text != lens] == [b.text for b in plain.system]
    assert lens not in [b.text for b in first.system]


def test_while_he_is_quiet_it_is_set_aside(signed_in: TestClient, providers: Providers) -> None:
    pick(signed_in, "psychodynamic")
    conversation = start(signed_in)
    check_in(signed_in, 1)
    say(signed_in, conversation["id"], "An invented line.")
    request = replies(providers)[-1]
    assert "Your state now: quiet." in shown(request)
    assert SHARED not in shown(request)


def test_the_questions_after_an_input_lean_on_it_too(
    signed_in: TestClient, providers: Providers
) -> None:
    seen: list[ToolCall] = []

    def nothing(request: ToolCall) -> dict[str, list[object]]:
        seen.append(request)
        return {"questions": []}

    providers.extraction.handlers["questions"] = nothing  # type: ignore[attr-defined]
    add(signed_in, providers, FIRST, 2)
    pick(signed_in, "cbt")
    add(signed_in, providers, "The dread came back on Sunday.", 8)
    plain, leaning = seen
    assert len(plain.system) == 1
    assert leaning.system[0] == plain.system[0]
    assert leaning.system[1].text == frameworks.block(Framework.CBT)


def test_the_files_are_drafts_and_say_a_reading_is_a_possibility() -> None:
    for framework in PICKED:
        sent = load_prompt(f"framework_{framework}", 1)
        assert sent.startswith("The way of understanding: ") and "<!--" not in sent
        assert "\n- Do not " in sent or "\n- Offer no " in sent
    assert "one possible reading" in SHARED and "It is not evidence." in SHARED


def test_the_database_knows_the_same_frameworks(account: Account) -> None:
    for framework in Framework:
        with user_session(account[0]) as session:
            session.scalars(select(UserSettings)).one().companion_framework = framework
