"""How Ljós answers when he is asked something (D-159). Invented data only."""

import re
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from atlas.companion import context
from atlas.companion.context import ANSWERING, ANSWERING_VERSION, build_context
from atlas.companion.prompts import load_prompt
from atlas.providers.base import ROOM_TO_THINK, ConversationRequest, Providers
from atlas.settings import get_settings
from tests.test_ask_about import ask, found_in, node
from tests.test_atlas_views import build
from tests.test_derived_retrieval import answer, model_of, replies, shown
from tests.test_memory import say
from tests.test_stance import start

BLOCK = load_prompt(ANSWERING, ANSWERING_VERSION)
# The kind of answer the owner asked for: what bears on it, what is known of people, one
# thing to try, and therapy as an addition.
WORKED = """What I would look at first is the dread, because you have said it comes before \
anyone has said a word to you.

For people who tend to pull back like this, staying away works in the short run. It feels safer, \
and the relief teaches you to do it again. One thing that often helps is to see that pull as a \
part of you that is trying to keep you safe, and not as something wrong with you.

You could try a journaling session tonight where you describe in detail how it feels just before \
you go quiet, and what it is afraid would happen. If it feels heavy, it is a good thing to take \
into therapy: a way of working called Internal Family Systems is made for that kind of tug."""


@pytest.mark.parametrize("state", ["listening", "curious", "playful"])
@pytest.mark.parametrize("stance", ["mirror", "coach", "challenger"])
def test_he_is_told_how_to_answer_whatever_the_stance(state: str, stance: str) -> None:
    built = build_context(state, [], stance=stance)
    assert [block.text for block in built.system].count(BLOCK) == 1
    assert built.prompt_version.endswith("+grounding_v4+answering_v1")


def test_on_a_hard_day_and_on_the_first_day_he_is_not() -> None:
    for built in (build_context("quiet", []), build_context("listening", [], first_meeting=True)):
        assert BLOCK not in [block.text for block in built.system]
        assert "answering" not in built.prompt_version


def test_the_file_is_marked_as_a_draft_and_keeps_the_floor() -> None:
    raw = (
        Path(context.__file__).parent / "prompts" / f"{ANSWERING}_v{ANSWERING_VERSION}.md"
    ).read_text()
    assert "DRAFT" in raw and "NOT been reviewed" in raw and "DRAFT" not in BLOCK
    assert "you name no condition or diagnosis" in BLOCK and "nothing about medicines" in BLOCK
    assert "you do not analyse" in BLOCK


def test_a_full_answer_about_a_rune_passes_every_check_and_keeps_its_paragraphs(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    build(signed_in, providers)

    def reply(request: ConversationRequest) -> dict[str, Any]:
        handle = re.search(r"\[(N\d+)\] dread \(", found_in(request))
        assert handle is not None
        return answer(WORKED, [handle.group(1)])

    model_of(providers).handlers["reply"] = reply
    stream = ask(signed_in, "node", node(account[0], "dread"))
    # Said at the first attempt, as it was written.
    [request] = replies(providers)
    # Room for what the model thinks before it writes; 1024 cut a full answer off (D-160).
    assert request.max_tokens >= ROOM_TO_THINK
    assert "When the owner asks you something:" in shown(request)
    [conversation] = signed_in.get("/api/v1/conversations").json()
    turns = signed_in.get(f"/api/v1/conversations/{conversation['id']}").json()["turns"]
    assert turns[-1]["text"] == WORKED
    assert '"label":"dread"' in stream


def test_a_small_limit_in_the_settings_still_leaves_him_room_to_think(
    signed_in: TestClient, providers: Providers, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "companion_max_tokens", 1024)
    say(signed_in, start(signed_in)["id"], "An invented line.")
    assert replies(providers)[-1].max_tokens == ROOM_TO_THINK
