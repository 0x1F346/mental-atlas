"""Derived items in Ljós's retrieval, always with their labels (M18-T5). Invented data only."""

import json
import re
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from atlas.companion import guard, topics
from atlas.companion.context import DERIVED_HEAD, build_context, retrieved_block
from atlas.companion.handles import DERIVED, Handles, Item
from atlas.companion.retrieval import DERIVED_ITEMS, retrieve
from atlas.companion.session import companion_session
from atlas.db.models import ConversationTurn, Node
from atlas.db.session import user_session
from atlas.providers.base import ConversationRequest, Providers
from atlas.providers.fakes import ScriptedConversationModel
from tests.test_atlas_views import build

API = "/api/v1"
# The fake embedder matches on shared words, so each message names what it looks for.
ABOUT_REVIEWS = "I felt dread before the review with Dana, went quiet, and then felt relief."
ABOUT_FOUND_OUT = "Sometimes I think I will be found out at work."
PATTERN = "dread, then going quiet, then relief"


def model_of(providers: Providers) -> ScriptedConversationModel:
    assert isinstance(providers.conversation, ScriptedConversationModel)
    return providers.conversation


def shown(request: ConversationRequest) -> str:
    return "\n".join(block.text for block in request.system)


def derived_handle(request: ConversationRequest, fragment: str) -> str:
    for line in shown(request).splitlines():
        found = re.search(r"\[(D\d+)\]", line)
        if found and fragment in line:
            return found.group(1)
    raise AssertionError("no derived line with that fragment was in the context")


def answer(text: str, cited: list[str]) -> dict[str, Any]:
    return {"text": text, "about_owner": True, "cited": cited, "notes": [], "natural_break": False}


def say(client: TestClient, words: str) -> list[dict[str, Any]]:
    conversation = client.post(f"{API}/conversations", json={}).json()["id"]
    sent = client.post(f"{API}/conversations/{conversation}/turns", json={"text": words})
    assert sent.status_code == 200
    return [json.loads(line) for line in sent.text.splitlines()]


def replies(providers: Providers) -> list[ConversationRequest]:
    return [r for r in model_of(providers).requests if r.purpose == "reply"]


def test_what_was_worked_out_about_a_found_concept_comes_with_it_and_its_label(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    build(signed_in, providers)
    with companion_session(account[0]) as session:
        found = retrieve(session, providers.embedder, ABOUT_REVIEWS)
        assert 0 < len(found.derived) <= DERIVED_ITEMS
        by_name = {item.name: item for item in found.derived}
        assert (by_name[PATTERN].type, by_name[PATTERN].status) == ("pattern", "hypothesis")
        # Never stated, and never a concept of the graph.
        assert all(item.status in ("hypothesis", "observed") for item in found.derived)
        assert not {item.id for item in found.derived} & {node.id for node in found.nodes}

        handles = Handles()
        block = retrieved_block(found, handles, 4000)
        assert DERIVED_HEAD in block
        line = next(row for row in block.splitlines() if PATTERN in row and "[D" in row)
        assert line == f"- [D1] pattern (hypothesis: nobody has said this directly): {PATTERN}"
        assert handles.get("D1") == Item(DERIVED, by_name[PATTERN].id, "hypothesis")
        # Every derived line carries a label.
        derived_lines = [row for row in block.splitlines() if re.match(r"- \[D\d+\]", row)]
        assert len(derived_lines) == len(found.derived)
        assert all("(hypothesis:" in row or "(observed:" in row for row in derived_lines)

        spot = retrieve(session, providers.embedder, ABOUT_FOUND_OUT)
        block = retrieved_block(spot, Handles(), 4000)
        assert (
            "blind spot (observed: their therapist has said this; the owner has not): "
            "I will be found out"
        ) in block

        # With nothing found there is no such part, and the prompt names the handles.
        assert DERIVED_HEAD not in retrieved_block(
            retrieve(session, providers.embedder, "zzz qqq"), Handles(), 4000
        )
        context = build_context("listening", [], session=session, found=found)
        assert "[D1]" in context.system[1].text and "grounding_v4" in context.prompt_version


def test_a_reply_resting_on_a_derived_item_is_worded_as_a_guess_and_its_chip_is_labelled(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    build(signed_in, providers)
    wording = [
        "Before a review you feel dread, go quiet, and then feel relief.",
        "I wonder whether there is a sequence here: dread, then going quiet, then relief.",
    ]
    model_of(providers).handlers["reply"] = lambda request: answer(
        wording.pop(0), [derived_handle(request, PATTERN)]
    )
    events = say(signed_in, ABOUT_REVIEWS)
    turn = events[-1]["turn"]
    assert turn["text"].startswith("I wonder whether")
    assert guard.NOT_HEDGED in replies(providers)[1].messages[-1].text
    (chip,) = turn["cited"]
    assert (chip["kind"], chip["derived_type"], chip["status"], chip["label"]) == (
        "derived", "pattern", "hypothesis", PATTERN,
    )  # fmt: skip
    assert chip.get("node_id") is None

    # An observation worked out by a job is worded as a guess as well.
    wording[:] = [
        "You believe you will be found out.",
        "Perhaps there is a fear of being found out.",
    ]
    model_of(providers).handlers["reply"] = lambda request: answer(
        wording.pop(0), [derived_handle(request, "blind spot")]
    )
    events = say(signed_in, ABOUT_FOUND_OUT)
    (chip,) = events[-1]["turn"]["cited"]
    assert events[-1]["turn"]["text"].startswith("Perhaps")
    assert (chip["derived_type"], chip["status"]) == ("blind_spot", "observed")

    # A deleted step takes the pattern out of retrieval and takes its chip away.
    with user_session(account[0]) as session:
        stored = session.scalars(
            select(ConversationTurn).where(ConversationTurn.role == "ljos")
        ).all()
        assert ["derived"] in [[c["kind"] for c in turn.cited] for turn in stored]
        cited = [Item(DERIVED, uuid.UUID(c["id"])) for turn in stored for c in turn.cited]
        assert guard.still_there(session, cited)
        session.execute(update(Node).where(Node.name == "dread").values(deleted_at=func.now()))
    with user_session(account[0]) as session:
        assert not guard.still_there(session, cited)
    with companion_session(account[0]) as session:
        found = retrieve(session, providers.embedder, ABOUT_REVIEWS)
        assert PATTERN not in [item.name for item in found.derived]
    conversations = signed_in.get(f"{API}/conversations").json()
    read = [signed_in.get(f"{API}/conversations/{c['id']}").json() for c in conversations]
    chips = [chip for c in read for turn in c["turns"] for chip in turn["cited"]]
    assert [chip["derived_type"] for chip in chips] == ["blind_spot"]


def test_nothing_derived_is_brought_from_a_subject_that_is_off_limits(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    build(signed_in, providers)
    with companion_session(account[0]) as session:
        assert retrieve(session, providers.embedder, ABOUT_REVIEWS).derived
    with user_session(account[0]) as session:
        topics.say_not_now(session, account[0], "work")
    with companion_session(account[0]) as session:
        assert retrieve(session, providers.embedder, ABOUT_REVIEWS).derived == []


def test_in_quiet_nothing_derived_is_voiced() -> None:
    handles = Handles()
    handle = handles.handle(DERIVED, uuid.uuid4(), "observed")
    reply = {"text": "Perhaps this comes round again.", "about_owner": True, "cited": [handle]}
    assert isinstance(guard.check(reply, handles, "an invented message"), guard.Reply)
    assert guard.check(reply, handles, "an invented message", guard.Limits(quiet=True)) == [
        guard.QUIET_HYPOTHESIS
    ]
    plain = {**reply, "text": "This comes round again."}
    assert guard.check(plain, handles, "an invented message") == [guard.NOT_HEDGED]
