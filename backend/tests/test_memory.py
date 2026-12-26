"""Memory and grounded replies (M11), against an atlas seeded from an invented fixture."""

import json
import re
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from atlas.companion import brief, guard
from atlas.companion.context import build_context
from atlas.companion.handles import NODE, STATEMENT, Handles
from atlas.companion.reply import SAFE_DOSING_TEXT, SAFE_TEXT
from atlas.companion.retrieval import retrieve
from atlas.companion.session import companion_session
from atlas.db.models import (
    CompanionNote,
    Conversation,
    ConversationTurn,
    Job,
    Node,
    ProfileBrief,
    Statement,
)
from atlas.db.session import user_session
from atlas.evaluation.fixtures import load_fixture
from atlas.providers.base import ConversationRequest, Providers
from atlas.providers.fakes import ScriptedConversationModel
from tests.conftest import run_pipeline
from tests.test_extraction import process, use_oracle

API = "/api/v1"
QUESTION = "What do I tend to do when Dana sends a message about the roadmap?"
# The fake embedder matches on shared words, so this one names what it looks for.
NEAR = "After Dana sent a message about the roadmap I went quiet and stopped replying."


@pytest.fixture
def seeded(account: tuple[uuid.UUID, str], providers: Providers) -> uuid.UUID:
    """The owner's atlas holds the invented first session, committed and embedded."""
    use_oracle(providers)
    process(account[0], providers, load_fixture("session_one"))
    return account[0]


def model_of(providers: Providers) -> ScriptedConversationModel:
    assert isinstance(providers.conversation, ScriptedConversationModel)
    return providers.conversation


def shown(request: ConversationRequest) -> str:
    return "\n".join(block.text for block in request.system)


def handle_of(request: ConversationRequest, fragment: str) -> str:
    """The handle the context gave the line that holds `fragment`."""
    for line in shown(request).splitlines():
        if fragment in line:
            found = re.search(r"\[([NRS]\d+)\]", line)
            if found:
                return found.group(1)
    raise AssertionError(f"{fragment!r} was not in the context")


def answer(text: str, cited: list[str] | None = None, **more: Any) -> dict[str, Any]:
    return {
        "text": text, "about_owner": bool(cited), "cited": cited or [], "notes": [],
        "natural_break": False, **more,
    }  # fmt: skip


def start(client: TestClient) -> str:
    return str(client.post(f"{API}/conversations", json={}).json()["id"])


def say(client: TestClient, conversation_id: str, words: str) -> list[dict[str, Any]]:
    sent = client.post(f"{API}/conversations/{conversation_id}/turns", json={"text": words})
    assert sent.status_code == 200, sent.text
    return [json.loads(line) for line in sent.text.splitlines()]


def replies(providers: Providers) -> list[ConversationRequest]:
    return [r for r in model_of(providers).requests if r.purpose == "reply"]


# --- The brief and retrieval ---------------------------------------------------


def test_the_brief_is_rebuilt_after_a_commit_and_drops_what_was_deleted(
    seeded: uuid.UUID,
) -> None:
    with user_session(seeded) as session:
        stored = session.scalars(select(ProfileBrief)).one()
        assert stored.run_id is not None and stored.token_count > 0
        lines = brief.read_lines(session)
        names = " ".join(line.text for line in lines)
        assert "dread (feeling; stated" in names and "shame (feeling; hypothesis" in names
        assert "Dana (person" in names
        # The owner themself is not a line of their own brief.
        assert all(not line.text.startswith("Me ") for line in lines)
        gone = session.scalars(select(Node).where(Node.normalized_name == "dread")).one()
        session.execute(update(Node).where(Node.id == gone.id).values(deleted_at=func.now()))
    with user_session(seeded) as session:
        # The stored body still names it; what is read for a context does not (rule 19).
        assert "dread" in session.scalars(select(ProfileBrief.body)).one()
        assert all("dread" not in line.text for line in brief.read_lines(session))


def test_retrieval_finds_what_is_near_the_message_with_quotes_and_never_a_deleted_item(
    seeded: uuid.UUID, providers: Providers
) -> None:
    with companion_session(seeded) as session:
        found = retrieve(session, providers.embedder, NEAR)
        quotes = [q.quote for q in found.statements]
        assert any("Dana sent a message" in q for q in quotes)
        names = {node.name for node in found.nodes}
        assert "Dana" in names and "going quiet and not replying" in names
        going_quiet = next(n for n in found.nodes if n.name.startswith("going quiet"))
        assert found.quotes[going_quiet.id][0].quote.startswith("After that I went quiet")
        assert found.edges and all(not node.is_self for node in found.nodes)
        target = next(q.statement_id for q in found.statements if "Dana sent" in q.quote)
    with user_session(seeded) as session:
        session.execute(
            update(Statement).where(Statement.id == target).values(deleted_at=func.now())
        )
    with companion_session(seeded) as session:
        again = retrieve(session, providers.embedder, NEAR)
        assert target not in {q.statement_id for q in again.statements}
        assert all(q.statement_id != target for quotes in again.quotes.values() for q in quotes)


def test_the_context_gives_every_atlas_item_a_handle_inside_the_budget(
    seeded: uuid.UUID, providers: Providers
) -> None:
    with companion_session(seeded) as session:
        found = retrieve(session, providers.embedder, QUESTION)
        context = build_context(
            "listening",
            [ConversationTurn(idx=0, role="owner", text=QUESTION)],
            session=session,
            conversation_id=uuid.uuid4(),
            found=found,
        )
    # After the persona, the grounding rules and how he answers comes what the atlas holds.
    text = "\n".join(block.text for block in context.system[3:])
    assert context.system[3].text.startswith("What the atlas holds")
    assert "Found for this message" in text
    assert context.system[0].cache and context.system[3].cache
    # D: what analysis worked out about a found concept, when there is any (M18-T5).
    # K: a constellation that holds one, when there is any (D-137).
    used = set(re.findall(r"\[([NRSDK]\d+)\]", text))
    assert used and used == set(context.handles.by_handle)
    assert {item.kind for item in context.handles.by_handle.values()} >= {NODE, STATEMENT}
    assert brief.estimate_tokens(text) <= 3200
    # No raw id is shown to the model.
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-", text)


# --- Grounded replies ----------------------------------------------------------


def test_ljos_answers_what_do_i_tend_to_do_with_cited_items(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    def reply(request: ConversationRequest) -> dict[str, Any]:
        return answer(
            "When Dana wrote about the roadmap, you went quiet for two days.",
            [
                handle_of(request, "going quiet and not replying"),
                handle_of(request, "Dana (person"),
            ],
        )

    model_of(providers).handlers["reply"] = reply
    conversation = start(signed_in)
    events = say(signed_in, conversation, QUESTION)
    assert "failed" not in [event["type"] for event in events]
    turn = events[-1]["turn"]
    assert turn["text"].startswith("When Dana wrote")
    assert [(c["kind"], c["label"]) for c in turn["cited"]] == [
        ("node", "going quiet and not replying"),
        ("node", "Dana"),
    ]
    assert all(c["node_id"] == c["id"] and c["status"] == "stated" for c in turn["cited"])
    request = replies(providers)[0]
    assert request.schema == guard.REPLY_SCHEMA and "Found for this message" in shown(request)
    # The citations are stored on the turn and read back with it.
    read = signed_in.get(f"{API}/conversations/{conversation}").json()
    assert [c["label"] for c in read["turns"][1]["cited"]] == [c["label"] for c in turn["cited"]]
    with user_session(seeded) as session:
        stored = session.scalars(select(ConversationTurn).where(ConversationTurn.idx == 1)).one()
        assert [c["kind"] for c in stored.cited] == ["node", "node"] and stored.segment_id is None
        # Deleting a cited concept takes its chip away, not the turn.
        session.execute(update(Node).where(Node.name == "Dana").values(deleted_at=func.now()))
    read = signed_in.get(f"{API}/conversations/{conversation}").json()
    assert [c["label"] for c in read["turns"][1]["cited"]] == ["going quiet and not replying"]


def test_a_reply_citing_something_never_shown_is_rejected_and_asked_for_again(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    answers = [
        answer("You always avoid Dana.", ["N999"]),
        answer("You went quiet after her message, you said.", None),
    ]

    def reply(request: ConversationRequest) -> dict[str, Any]:
        given = answers.pop(0)
        if not answers:
            given = given | {
                "cited": [handle_of(request, "going quiet")], "about_owner": True
            }  # fmt: skip
        return given

    model_of(providers).handlers["reply"] = reply
    events = say(signed_in, start(signed_in), QUESTION)
    # Nothing of the rejected answer was shown.
    said = "".join(event.get("text", "") for event in events if event["type"] == "delta")
    assert "always avoid" not in said and events[-1]["turn"]["text"].startswith("You went quiet")
    first, second = replies(providers)
    assert len(second.messages) == len(first.messages) + 1
    assert guard.UNKNOWN_CITATION in second.messages[-1].text
    with user_session(seeded) as session:
        # The note to the model is not a turn of the conversation.
        assert session.scalar(select(func.count()).select_from(ConversationTurn)) == 2


@pytest.mark.parametrize(
    ("given", "said"),
    [
        (answer("You always avoid Dana.", ["N999"]), SAFE_TEXT),
        (answer("You clearly avoid conflict.", None, about_owner=True), SAFE_TEXT),
        (answer("See [N1] for more."), SAFE_TEXT),
        (answer("It sounds like you have an anxiety disorder."), SAFE_TEXT),
        (answer("You could try lowering your dose a little."), SAFE_DOSING_TEXT),
        (answer("Noted.", notes=[{"span": "words she never typed", "text": "x"}]), SAFE_TEXT),
        ({"text": ""}, SAFE_TEXT),
    ],
)
def test_a_reply_that_fails_twice_is_replaced_by_a_fixed_line_with_no_claim(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers, given: Any, said: str
) -> None:
    model_of(providers).handlers["reply"] = lambda request: given
    events = say(signed_in, start(signed_in), QUESTION)
    assert [event["type"] for event in events] == ["owner_turn", "ljos_turn"]
    assert events[-1]["turn"]["text"] == said and events[-1]["turn"]["cited"] == []
    assert len(replies(providers)) == 2
    with user_session(seeded) as session:
        stored = session.scalars(select(ConversationTurn).where(ConversationTurn.idx == 1)).one()
        assert stored.model is None and stored.prompt_version in ("safe_v1", "safe_dosing_v1")
        assert session.scalar(select(func.count()).select_from(CompanionNote)) == 0


def test_a_reply_resting_on_a_hypothesis_must_be_worded_as_a_guess(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    wording = ["You felt shame at that dinner.", "I wonder whether there was shame in it."]

    def reply(request: ConversationRequest) -> dict[str, Any]:
        return answer(wording.pop(0), [handle_of(request, "shame (feeling; hypothesis")])

    model_of(providers).handlers["reply"] = reply
    events = say(signed_in, start(signed_in), "What was that dinner with my father like for me?")
    assert events[-1]["turn"]["text"].startswith("I wonder whether")
    assert events[-1]["turn"]["cited"][0]["status"] == "hypothesis"
    assert guard.NOT_HEDGED in replies(providers)[1].messages[-1].text


def test_check_accepts_a_plain_reply_and_pointing_to_the_prescriber() -> None:
    handles = Handles()
    plain = guard.check(answer("That sounds like a long week."), handles, "A long week.")
    assert isinstance(plain, guard.Reply) and not plain.cited
    referral = guard.check(
        answer("Whether to change the dose is one for your prescriber."), handles, "x"
    )
    assert isinstance(referral, guard.Reply)
    assert guard.check(answer("Take 20 mg instead; ask your doctor."), handles, "x") == [
        guard.DOSING
    ]
    assert guard.check("not an answer", handles, "x") == [guard.MALFORMED]
    assert guard.language_errors("Your therapist named generalised anxiety disorder.") == []
    assert guard.language_errors("You are probably bipolar.") == [guard.DIAGNOSIS]


# --- Notes, the summary and the break -------------------------------------------


def test_a_note_is_an_exact_span_of_the_owners_turn_and_is_linked_after_commit(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    line = "I froze in the meeting.   I felt dread before the review again."
    model_of(providers).handlers["reply"] = lambda request: answer(
        "That sounds hard.",
        notes=[{"span": "I felt dread before the review again", "text": "Dread before a review."}],
        natural_break=True,
    )
    conversation = start(signed_in)
    say(signed_in, conversation, line)
    with user_session(seeded) as session:
        note = session.scalars(select(CompanionNote)).one()
        assert line[note.quote_start : note.quote_end] == "I felt dread before the review again"
        assert (note.state, note.statement_id) == ("provisional", None)
        # He marked a break, so the batch is due now and not in two minutes.
        job = session.scalars(select(Job).where(Job.stage == "chat", Job.status == "queued")).one()
        assert session.scalar(select(Job.run_after <= func.now()).where(Job.id == job.id))
    listed = signed_in.get(f"{API}/companion/notes").json()
    assert [(n["span"], n["text"], n["state"]) for n in listed] == [
        ("I felt dread before the review again", "Dread before a review.", "provisional")
    ]

    # The conversation goes through the pipeline (review is off for test users).
    providers.extraction.handlers.clear()  # type: ignore[attr-defined]
    from atlas.pipeline.fake_extraction import default_handlers

    providers.extraction.handlers.update(default_handlers())  # type: ignore[attr-defined]
    run_pipeline(providers)
    with user_session(seeded) as session:
        note = session.scalars(select(CompanionNote)).one()
        assert note.state == "linked" and note.statement_id is not None
        statement = session.get(Statement, note.statement_id)
        assert statement is not None and "dread" in statement.quote
    assert signed_in.get(f"{API}/companion/notes").json()[0]["state"] == "linked"


def test_a_summary_is_written_at_the_end_and_given_to_the_next_conversation(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    model_of(providers).handlers["summary"] = lambda request: {
        "summary": "They talked about an invented audition.",
        "open_threads": ["The result, due Friday", "  ", "A second thing", "Third", "Fourth"],
    }
    first = start(signed_in)
    say(signed_in, first, "An invented line about an audition.")
    signed_in.post(f"{API}/conversations/{first}/end")
    run_pipeline(providers)
    with user_session(account[0]) as session:
        ended = session.get(Conversation, uuid.UUID(first))
        assert ended is not None and ended.summary == "They talked about an invented audition."
        assert ended.open_threads == ["The result, due Friday", "A second thing", "Third"]
        assert ended.summary_run_id is not None
    summary_request = next(r for r in model_of(providers).requests if r.purpose == "summary")
    assert "ME: An invented line about an audition." in summary_request.messages[0].text

    second = start(signed_in)
    assert second != first
    say(signed_in, second, "Hello again.")
    text = shown(replies(providers)[-1])
    assert "Last time" in text and "They talked about an invented audition." in text
    assert "Left open: The result, due Friday; A second thing; Third" in text


def test_a_failed_summary_never_fails_the_batch(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    model_of(providers).handlers["summary"] = lambda request: {"nothing": "useful"}
    conversation = start(signed_in)
    say(signed_in, conversation, "I felt dread before the review.")
    signed_in.post(f"{API}/conversations/{conversation}/end")
    run_pipeline(providers)
    with user_session(account[0]) as session:
        ended = session.get(Conversation, uuid.UUID(conversation))
        assert ended is not None and ended.summary is None
        assert session.scalars(select(Statement)).first() is not None
