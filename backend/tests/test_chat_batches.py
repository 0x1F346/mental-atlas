"""A conversation into the atlas, in batches (M10). Invented text only."""

import json
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from atlas.db.live import all_rows
from atlas.db.models import (
    Conversation,
    ConversationTurn,
    Edge,
    Evidence,
    Job,
    Node,
    ReviewDecision,
    Run,
    Segment,
    Source,
    Statement,
)
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import SourceKind
from atlas.pipeline import chat, sources
from atlas.pipeline.commit import proposal_runs
from atlas.pipeline.prompts import load_prompt
from atlas.pipeline.review import resume_after_review, segment_starts
from atlas.pipeline.stages import Stage
from atlas.pipeline.statements import CHAT_PROMPT, CHAT_PROMPT_VERSION
from atlas.providers.base import Providers
from atlas.providers.fakes import ScriptedConversationModel
from atlas.review.items import Verdict, proposed_items
from atlas.review.modes import ReviewMode, set_review_modes
from tests.conftest import run_pipeline

API = "/api/v1"
# What the scripted Ljós says. A sentence the fake extractor would take as a statement
# if it were ever shown to it as a segment.
LJOS_LINE = "It sounds like you felt dread about the review with Dana."


def ljos_says(providers: Providers, line: str = LJOS_LINE) -> None:
    assert isinstance(providers.conversation, ScriptedConversationModel)
    providers.conversation.handlers["reply"] = lambda request: line


def start(client: TestClient) -> str:
    return str(client.post(f"{API}/conversations", json={}).json()["id"])


def say(client: TestClient, conversation_id: str, words: str) -> None:
    sent = client.post(f"{API}/conversations/{conversation_id}/turns", json={"text": words})
    assert sent.status_code == 200, sent.text
    assert json.loads(sent.text.splitlines()[-1])["type"] == "ljos_turn"


def pause_passes(user_id: uuid.UUID) -> None:
    """Two quiet minutes go by: the waiting batch request becomes due."""
    with user_session(user_id) as session:
        session.execute(
            update(Job)
            .where(Job.stage == "chat", Job.status == "queued")
            .values(run_after=func.now())
        )


def review_on(user_id: uuid.UUID) -> None:
    """Test users start with review off; the owner's default for every kind is on."""
    with user_session(user_id) as session:
        set_review_modes(session, user_id, {SourceKind.CHAT: ReviewMode.ALWAYS})


def the_source(session: Session) -> Source:
    return session.scalars(select(Source).where(Source.kind == "chat")).one()


def commit_review(user_id: uuid.UUID, providers: Providers) -> None:
    with user_session(user_id) as session:
        resume_after_review(session, the_source(session))
    run_pipeline(providers)


def counts(session: Session) -> dict[str, int]:
    return {
        model.__tablename__: session.scalar(all_rows(select(func.count()).select_from(model))) or 0
        for model in (Statement, Node, Edge, Evidence, Segment)
    }


def ranges(session: Session, kind: str) -> list[tuple[int | None, int | None, str]]:
    return [
        (run.segment_from, run.segment_to, run.status)
        for run in session.scalars(
            select(Run).where(Run.kind == kind).order_by(Run.started_at, Run.id)
        )
    ]


def test_a_conversation_reaches_the_map_through_the_pipeline_after_review(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    review_on(user_id)
    ljos_says(providers)
    conversation = start(signed_in)
    say(signed_in, conversation, "I felt dread before the review. Dana is my manager.")
    say(signed_in, conversation, "Yes.")
    say(signed_in, conversation, "I went for a run afterwards and felt calm.")

    with user_session(user_id) as session:
        source = the_source(session)
        assert source.status == "open" and source.title.startswith("Conversation with Ljós")
        assert session.get(Conversation, uuid.UUID(conversation)).source_id == source.id  # type: ignore[union-attr]
        # One batch request waits for the two-minute pause, however many turns came.
        waiting = session.scalars(select(Job).where(Job.status == "queued")).all()
        assert [job.stage for job in waiting] == ["chat"]
        delay = session.scalar(
            select(func.extract("epoch", Job.run_after - func.now())).where(Job.id == waiting[0].id)
        )
        assert delay is not None and 100 < float(delay) <= chat.PAUSE_SECONDS
        assert session.scalar(select(func.count()).select_from(Segment)) == 0
    # Nothing is due yet, so the worker does nothing.
    assert run_pipeline(providers) == 0

    ended = signed_in.post(f"{API}/conversations/{conversation}/end").json()
    assert ended["ended_at"] and ended["review_waiting"] is False
    run_pipeline(providers)

    with user_session(user_id) as session:
        source = the_source(session)
        # Review is on for conversations by default: nothing is on the map yet (rule 18).
        assert source.status == "needs_review"
        assert counts(session) | {"segments": 3} == {
            "statements": 0, "nodes": counts(session)["nodes"], "edges": 0, "evidence": 0,
            "segments": 3,
        }  # fmt: skip
        turns = session.scalars(select(ConversationTurn).order_by(ConversationTurn.idx)).all()
        segments = session.scalars(select(Segment).order_by(Segment.idx)).all()
        # Only the owner's turns became segments, in order, with their exact text.
        assert [t.segment_id for t in turns if t.role == "owner"] == [s.id for s in segments]
        assert [t.segment_id for t in turns if t.role == "ljos"] == [None, None, None]
        assert [s.text for s in segments] == [t.text for t in turns if t.role == "owner"]
        assert ranges(session, "statements") == [(0, 2, "succeeded")]
        assert ranges(session, "concepts") == [(0, 2, "succeeded")]
        statements_run = session.scalars(select(Run).where(Run.kind == "statements")).one()
        assert statements_run.prompt_version == "statements_chat_v1"
    listed = signed_in.get(f"{API}/conversations/{conversation}").json()
    assert listed["review_waiting"] is True and listed["source_id"]
    # The review window reads it like any other source.
    window = signed_in.get(f"{API}/sources/{listed['source_id']}/review")
    assert window.status_code == 200, window.text

    commit_review(user_id, providers)
    with user_session(user_id) as session:
        assert the_source(session).status == "ready"
        statements = session.scalars(select(Statement)).all()
        assert len(statements) >= 3
        assert {s.speaker_role for s in statements} == {"self"}
        owner_segments = set(session.scalars(select(Segment.id)))
        assert {s.segment_id for s in statements} <= owner_segments
        assert (session.scalar(select(func.count()).select_from(Evidence)) or 0) > 0
        assert ranges(session, "commit") == [(0, 2, "succeeded")]
    assert signed_in.get(f"{API}/conversations/{conversation}").json()["review_waiting"] is False


def test_no_statement_ever_quotes_a_turn_of_ljos(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    """M10-T6. Ljós says something that reads like a statement, and the owner only agrees."""
    user_id = account[0]
    ljos_says(providers)
    conversation = start(signed_in)
    say(signed_in, conversation, "The week was long and I slept badly on Tuesday.")
    say(signed_in, conversation, "Yes, exactly.")
    signed_in.post(f"{API}/conversations/{conversation}/end")
    run_pipeline(providers)

    with user_session(user_id) as session:
        assert the_source(session).status == "ready"
        ljos_turns = session.scalars(
            select(ConversationTurn).where(ConversationTurn.role == "ljos")
        ).all()
        assert ljos_turns and all(turn.segment_id is None for turn in ljos_turns)
        owner_text = {
            turn.segment_id: turn.text
            for turn in session.scalars(
                select(ConversationTurn).where(ConversationTurn.role == "owner")
            )
        }
        statements = session.scalars(all_rows(select(Statement))).all()
        assert statements
        for statement in statements:
            # Every quote is an exact piece of the owner's own turn.
            assert statement.quote in owner_text[statement.segment_id]
            assert "dread" not in statement.quote and "dread" not in statement.text
        # No segment anywhere holds his words.
        assert not session.scalars(select(Segment).where(Segment.text.contains("dread"))).all()
        # The model was shown his line, marked as context, and never as a segment.
        assert all(
            not s.text.startswith("It sounds like") for s in session.scalars(select(Segment))
        )


def test_the_chat_prompt_shows_ljos_as_context_without_a_segment_id(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    ljos_says(providers)
    conversation = start(signed_in)
    say(signed_in, conversation, "I felt dread before the review.")
    say(signed_in, conversation, "Dana is my manager.")
    signed_in.post(f"{API}/conversations/{conversation}/end")
    seen: list[Any] = []
    extraction = providers.extraction
    original = extraction.call

    def spy(request: Any) -> Any:
        seen.append(request)
        return original(request)

    extraction.call = spy  # type: ignore[method-assign]
    run_pipeline(providers)
    asked = next(request for request in seen if request.purpose == "statements")
    assert asked.system[0].text == load_prompt(CHAT_PROMPT, CHAT_PROMPT_VERSION)
    transcript = asked.system[1].text.splitlines()
    assert "[S0] ME: I felt dread before the review." in transcript
    assert f"LJOS (context only, never a statement): {LJOS_LINE}" in transcript
    assert "[S1] ME: Dana is my manager." in transcript
    # His reply after the owner's last turn is left out; nothing of his has a handle.
    assert transcript[-1].startswith("[S1] ME:")
    assert [s["role"] for s in asked.context["segments"]] == ["self", "self"]


def test_later_turns_make_a_second_batch_and_the_first_is_left_alone(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    conversation = start(signed_in)
    say(signed_in, conversation, "I felt dread before the review.")
    pause_passes(user_id)
    run_pipeline(providers)
    with user_session(user_id) as session:
        first = counts(session)
        first_ids = set(session.scalars(select(Statement.id)))
        assert first["statements"] >= 1 and the_source(session).status == "ready"

    say(signed_in, conversation, "Dana is my manager. I went for a run and felt calm.")
    pause_passes(user_id)
    run_pipeline(providers)
    with user_session(user_id) as session:
        second = counts(session)
        assert second["statements"] > first["statements"] and second["segments"] == 2
        # The first batch's rows are the same rows: nothing of it was written again.
        assert first_ids <= set(session.scalars(select(Statement.id)))
        for kind in ("statements", "concepts", "commit"):
            assert ranges(session, kind) == [(0, 0, "succeeded"), (1, 1, "succeeded")]

    # A request with nothing new changes nothing.
    with user_session(user_id) as session:
        found = session.get(Conversation, uuid.UUID(conversation))
        assert found is not None
        chat.queue_batch(session, found, delay_seconds=0)
    run_pipeline(providers)
    with user_session(user_id) as session:
        assert counts(session) == second and the_source(session).status == "ready"


def test_turns_that_arrive_before_the_review_join_the_waiting_batch(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    review_on(user_id)
    conversation = start(signed_in)
    say(signed_in, conversation, "I felt dread before the review.")
    pause_passes(user_id)
    run_pipeline(providers)
    with user_session(user_id) as session:
        source = the_source(session)
        assert source.status == "needs_review"
        _, run, drafts = proposal_runs(session, source)
        assert run.raw_output is not None
        items = proposed_items(
            source.id, drafts, run.raw_output["proposal"], segment_starts(session, source.id)
        )
        item = next(i for i in items if i.kind.value == "statement")
        session.add(
            ReviewDecision(
                user_id=user_id, source_id=source.id, run_id=run.id, item_kind=item.kind.value,
                item_key=item.key, fingerprint=item.fingerprint, verdict=Verdict.REJECTED.value,
            )
        )  # fmt: skip

    say(signed_in, conversation, "Dana is my manager.")
    pause_passes(user_id)
    run_pipeline(providers)
    with user_session(user_id) as session:
        source = the_source(session)
        assert source.status == "needs_review"
        # One proposal waits, over both turns; the earlier one is retracted.
        assert ranges(session, "concepts") == [(0, 0, "retracted"), (0, 1, "succeeded")]
        _, run, _ = proposal_runs(session, source)
        assert (run.segment_from, run.segment_to) == (0, 1)
        # The owner's decision came with it.
        carried = session.scalars(
            select(ReviewDecision).where(ReviewDecision.run_id == run.id)
        ).all()
        assert [d.verdict for d in carried] == ["rejected"] and carried[0].carried_from
        assert counts(session)["statements"] == 0

    commit_review(user_id, providers)
    with user_session(user_id) as session:
        assert the_source(session).status == "ready"
        assert ranges(session, "commit") == [(0, 1, "succeeded")]
        quotes = set(session.scalars(select(Statement.quote)))
        assert "Dana is my manager" in quotes and not any("dread" in q for q in quotes)


def test_processing_a_conversation_twice_leaves_identical_row_counts(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    conversation = start(signed_in)
    say(signed_in, conversation, "I felt dread before the review. Dana is my manager.")
    pause_passes(user_id)
    run_pipeline(providers)
    say(signed_in, conversation, "I went for a run afterwards and felt calm.")
    signed_in.post(f"{API}/conversations/{conversation}/end")
    run_pipeline(providers)

    def snapshot() -> dict[str, Any]:
        with user_session(user_id) as session:
            assert the_source(session).status == "ready"
            return counts(session) | {
                "quotes": sorted(session.scalars(select(Statement.quote))),
                "names": sorted(session.scalars(select(Node.name))),
            }

    before = snapshot()
    assert before["statements"] >= 3
    for _ in range(2):
        with user_session(user_id) as session:
            source = the_source(session)
            sources.reprocess(session, source, Stage.STATEMENTS)
        run_pipeline(providers)
        assert snapshot() == before
    with user_session(user_id) as session:
        # Reprocessing retracted every batch and made one over all the segments.
        live = [r for r in ranges(session, "commit") if r[2] == "succeeded"]
        assert live == [(0, 1, "succeeded")]
        assert all(
            status == "retracted"
            for start_, end, status in ranges(session, "statements")
            if (start_, end) != (0, 1)
        )


def test_a_chat_source_cannot_be_made_by_the_companion_role(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    import pytest
    from sqlalchemy.exc import ProgrammingError

    from atlas.companion.session import companion_session

    conversation = start(signed_in)
    with pytest.raises(ProgrammingError), companion_session(account[0]) as session:
        chat.ensure_source(session, session.get(Conversation, uuid.UUID(conversation)))  # type: ignore[arg-type]
    with pytest.raises(ProgrammingError), companion_session(account[0]) as session:
        session.execute(text("UPDATE segments SET text = 'x'"))
