"""Questions after an input, and their answers (D-148). Invented text only."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.companion import topics
from atlas.db.models import CompanionState, FollowUpQuestion, Run, Source, Statement
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import SourceKind
from atlas.insights import runner as insights
from atlas.providers.base import Providers, ToolCall
from atlas.questions import answers, ask
from atlas.review.modes import ReviewMode, set_review_modes
from atlas.settings import get_settings
from tests.conftest import run_pipeline
from tests.test_item_edits import API, done, landmark
from tests.test_proposed_changes import FIRST, add

type Account = tuple[uuid.UUID, str]
WHEN = "When did the dread first come before a review?"


def asks(providers: Providers, *questions: dict[str, Any]) -> list[ToolCall]:
    """Has the fake model ask these; `about` holds names. Returns the calls it was asked."""
    calls: list[ToolCall] = []

    def answer(request: ToolCall) -> dict[str, Any]:
        calls.append(request)
        handles = {c["name"]: handle for handle, c in request.context["concepts"].items()}
        return {
            "questions": [
                {"tier": "light", **q, "about": [handles.get(name, name) for name in q["about"]]}
                for q in questions
            ]
        }

    providers.extraction.handlers["questions"] = answer  # type: ignore[attr-defined]
    return calls


def waiting(client: TestClient) -> list[dict[str, Any]]:
    listed: list[dict[str, Any]] = client.get(f"{API}/questions").json()
    return listed


def test_a_question_waits_with_its_source_and_what_it_is_about(
    signed_in: TestClient, providers: Providers
) -> None:
    calls = asks(providers, {"text": WHEN, "about": ["dread"]})
    source_id = add(signed_in, providers, FIRST, 2)
    [question] = waiting(signed_in)
    assert question["text"] == WHEN and question["source_id"] == source_id
    assert [c["name"] for c in question["concepts"]] == ["dread"]
    cards = signed_in.get(f"{API}/home").json()["cards"]
    offered = [card for card in cards if card["kind"] == "question"]
    assert [(card["title"], card["href"]) for card in offered] == [
        ("A question for you", "/questions")
    ]
    # The owner's own concept is not something to ask about.
    assert "Me" not in {c["name"] for c in calls[0].context["concepts"].values()}


def test_asking_nothing_is_a_whole_answer(signed_in: TestClient, providers: Providers) -> None:
    calls = asks(providers)
    add(signed_in, providers, FIRST, 2)
    assert len(calls) == 1 and waiting(signed_in) == []


def test_there_is_no_target_and_a_ceiling(signed_in: TestClient, providers: Providers) -> None:
    many = [{"text": f"Invented question number {i}?", "about": ["dread"]} for i in range(30)]
    asks(providers, *many)
    add(signed_in, providers, FIRST, 2)
    assert len(waiting(signed_in)) == ask.MOST_QUESTIONS


@pytest.mark.parametrize(
    "question",
    [
        {"text": "", "about": ["dread"]},
        {"text": "What is N1 like?", "about": ["dread"]},
        {"text": WHEN, "about": []},
        {"text": WHEN, "about": ["something it was not shown"]},
        {"text": WHEN, "about": ["dread"], "tier": "sensitive"},
        {"text": WHEN, "about": ["dread"], "tier": "a tier there is not"},
        {"text": "Do you have an anxiety disorder?", "about": ["dread"]},
    ],
)
def test_a_question_that_breaks_a_rule_never_reaches_the_owner(
    signed_in: TestClient, providers: Providers, question: dict[str, Any]
) -> None:
    asks(providers, question)
    add(signed_in, providers, FIRST, 2)
    assert waiting(signed_in) == []


def test_the_sensitive_tier_opens_only_with_the_owners_switch(
    signed_in: TestClient, providers: Providers, account: Account
) -> None:
    with user_session(account[0]) as session:
        session.add(CompanionState(user_id=account[0], sensitive_tiers_opened=True))
    asks(providers, {"text": WHEN, "about": ["dread"], "tier": "sensitive"})
    add(signed_in, providers, FIRST, 2)
    assert len(waiting(signed_in)) == 1


def test_what_is_off_limits_is_not_shown_not_asked_and_not_kept_waiting(
    signed_in: TestClient, providers: Providers, account: Account
) -> None:
    calls = asks(providers, {"text": WHEN, "about": ["dread"]})
    add(signed_in, providers, FIRST, 2)
    assert len(waiting(signed_in)) == 1
    dread = landmark(signed_in, "dread")
    with user_session(account[0]) as session:
        topics.set_preference(session, account[0], topics.NODE, dread["id"], topics.NOT_NOW)
    assert waiting(signed_in) == []

    # About something else, and naming it all the same.
    asks(providers, {"text": "Does shame come with the dread?", "about": ["shame"]})
    add(signed_in, providers, FIRST + " It was the same again.", 9)
    assert waiting(signed_in) == []
    asks(providers, {"text": WHEN, "about": ["dread"]})
    add(signed_in, providers, FIRST + " And once more.", 12)
    assert waiting(signed_in) == [] and len(calls) == 1


def test_a_question_goes_with_the_concept_it_is_about(
    signed_in: TestClient, providers: Providers
) -> None:
    asks(providers, {"text": WHEN, "about": ["dread"]})
    add(signed_in, providers, FIRST, 2)
    dread = landmark(signed_in, "dread")
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{dread['id']}"))
    assert waiting(signed_in) == []


def test_a_question_about_what_is_gone_is_not_shown_to_a_model_again(
    signed_in: TestClient, providers: Providers
) -> None:
    asks(providers, {"text": WHEN, "about": ["dread"]})
    add(signed_in, providers, FIRST, 2)
    [question] = waiting(signed_in)
    answer_id = signed_in.post(
        f"{API}/questions/{question['id']}/answer", json={"text": "I felt afraid at school."}
    ).json()["source_id"]
    run_pipeline(providers)
    calls = asks(providers)
    add(signed_in, providers, "I was so ashamed of it.", 9)
    assert WHEN in calls[-1].user[0].text
    dread = landmark(signed_in, "dread")
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{dread['id']}"))

    # Neither when the next source is asked about, nor when the answer is read again.
    add(signed_in, providers, "I was so ashamed of it again.", 12)
    assert len(calls) == 2 and WHEN not in calls[-1].user[0].text
    seen: list[ToolCall] = []
    usual = providers.extraction.handlers["statements"]  # type: ignore[attr-defined]

    def statements(request: ToolCall) -> dict[str, Any]:
        seen.append(request)
        found: dict[str, Any] = usual(request)
        return found

    providers.extraction.handlers["statements"] = statements  # type: ignore[attr-defined]
    signed_in.post(f"{API}/sources/{answer_id}/reprocess", json={"stage": "statements"})
    run_pipeline(providers)
    assert seen and all(WHEN not in block.text for block in seen[0].system)


def test_a_question_replaced_while_the_owner_wrote_is_closed_and_nothing_is_lost_silently(
    signed_in: TestClient, providers: Providers, account: Account
) -> None:
    asks(providers, {"text": WHEN, "about": ["dread"]})
    add(signed_in, providers, FIRST, 2)
    with user_session(account[0]) as session, user_session(account[0]) as other:
        [question] = session.scalars(select(FollowUpQuestion)).all()
        # Another reading of the source takes its place in between.
        other.delete(other.get_one(FollowUpQuestion, question.id))
        other.commit()
        with pytest.raises(answers.QuestionClosed):
            answers.dismiss(session, question, None)


def test_what_was_put_away_long_ago_is_still_not_asked_again(
    signed_in: TestClient,
    providers: Providers,
    account: Account,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = asks(providers, {"text": WHEN, "about": ["dread"]})
    source_id = add(signed_in, providers, FIRST, 2)
    [question] = waiting(signed_in)
    signed_in.post(f"{API}/questions/{question['id']}/dismiss", json={})
    # More has been asked since than one call shows.
    monkeypatch.setattr(ask, "MOST_ASKED", 0)
    signed_in.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "concepts"})
    run_pipeline(providers)
    assert len(calls) == 2 and WHEN not in calls[-1].user[0].text
    assert waiting(signed_in) == []


def test_an_answer_is_a_source_of_its_own_and_the_question_is_never_evidence(
    signed_in: TestClient, providers: Providers, account: Account
) -> None:
    asks(providers, {"text": WHEN, "about": ["dread"]})
    add(signed_in, providers, FIRST, 2)
    with user_session(account[0]) as session:
        set_review_modes(session, account[0], {SourceKind.ANSWER: ReviewMode.ALWAYS})
    seen: list[ToolCall] = []
    usual = providers.extraction.handlers["statements"]  # type: ignore[attr-defined]

    def statements(request: ToolCall) -> dict[str, Any]:
        """Quotes the question beside what the owner wrote."""
        seen.append(request)
        found: dict[str, Any] = usual(request)
        stolen = {**found["statements"][0], "quote": WHEN.rstrip("?")}
        return {"statements": [*found["statements"], stolen]}

    providers.extraction.handlers["statements"] = statements  # type: ignore[attr-defined]
    [question] = waiting(signed_in)
    calls = asks(providers)
    sent = signed_in.post(
        f"{API}/questions/{question['id']}/answer", json={"text": " I felt dread at school. "}
    )
    assert sent.status_code == 201, sent.text
    source_id = sent.json()["source_id"]
    assert waiting(signed_in) == []
    run_pipeline(providers)

    source = signed_in.get(f"{API}/sources/{source_id}").json()
    assert (source["kind"], source["status"]) == ("answer", "needs_review")
    assert source["question"] == WHEN
    # Extraction was given the question to understand the answer by.
    assert any(WHEN in block.text for block in seen[0].system)
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    quotes = [s["quote"] for s in doc["statements"]]
    assert quotes == ["I felt dread at school"]
    # An answer is not asked about in turn.
    signed_in.post(f"{API}/sources/{source_id}/review/bulk", json={})
    signed_in.post(f"{API}/sources/{source_id}/review/commit")
    run_pipeline(providers)
    assert calls == []
    with user_session(account[0]) as session:
        said = session.scalars(select(Statement.quote)).all()
        assert all(WHEN.rstrip("?") not in quote for quote in said)


def test_a_question_is_answered_or_put_away_once(
    signed_in: TestClient, providers: Providers, account: Account
) -> None:
    asks(
        providers,
        {"text": WHEN, "about": ["dread"]},
        {"text": "Who was there?", "about": ["dread"]},
    )
    add(signed_in, providers, FIRST, 2)
    first, second = waiting(signed_in)
    gone = signed_in.post(
        f"{API}/questions/{first['id']}/dismiss", json={"reason": " Not useful. "}
    )
    assert gone.status_code == 204
    assert signed_in.post(f"{API}/questions/{second['id']}/dismiss", json={}).status_code == 204
    for path, body in (("answer", {"text": "Late."}), ("dismiss", {})):
        again = signed_in.post(f"{API}/questions/{first['id']}/{path}", json=body)
        assert again.json()["error"]["code"] == "question_closed"
    blank = signed_in.post(f"{API}/questions/{first['id']}/answer", json={"text": "  "})
    assert blank.status_code == 422
    missing = signed_in.post(f"{API}/questions/{uuid.uuid4()}/dismiss", json={})
    assert missing.status_code == 404
    with user_session(account[0]) as session:
        reasons = session.scalars(select(FollowUpQuestion.dismiss_reason)).all()
        assert set(reasons) == {"Not useful.", None}


def test_reading_a_source_again_replaces_only_what_is_still_open(
    signed_in: TestClient, providers: Providers, account: Account
) -> None:
    asks(
        providers,
        {"text": WHEN, "about": ["dread"]},
        {"text": "Who was there?", "about": ["dread"]},
    )
    source_id = add(signed_in, providers, FIRST, 2)
    first = next(q for q in waiting(signed_in) if q["text"] == WHEN)
    signed_in.post(f"{API}/questions/{first['id']}/dismiss", json={})
    signed_in.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "concepts"})
    run_pipeline(providers)
    # What was put away is not asked again.
    assert [q["text"] for q in waiting(signed_in)] == ["Who was there?"]
    with user_session(account[0]) as session:
        kept = select(func.count()).select_from(Run).where(Run.kind == insights.run_kind(ask.KIND))
        assert session.scalar(kept) == 1


def test_deleting_the_source_takes_its_questions_and_leaves_the_answer(
    signed_in: TestClient, providers: Providers, account: Account
) -> None:
    asks(providers, {"text": WHEN, "about": ["dread"]})
    source_id = add(signed_in, providers, FIRST, 2)
    [question] = waiting(signed_in)
    answer_id = signed_in.post(
        f"{API}/questions/{question['id']}/answer", json={"text": "I felt dread at school."}
    ).json()["source_id"]
    run_pipeline(providers)
    signed_in.delete(f"{API}/sources/{source_id}")
    run_pipeline(providers)
    left = signed_in.get(f"{API}/sources/{answer_id}").json()
    assert left["status"] == "ready" and left["question"] is None
    # The run that asked names the source, so it goes too.
    with user_session(account[0]) as session:
        kept = select(func.count()).select_from(Run).where(Run.kind == insights.run_kind(ask.KIND))
        assert session.scalar(kept) == 0


@pytest.mark.parametrize("kind", ["chat", "check_in", "answer", "archive", "test_data"])
def test_not_every_kind_of_source_is_asked_about(kind: str) -> None:
    assert kind not in ask.ASKED_ABOUT


def test_nothing_is_asked_while_the_jobs_are_switched_off(
    signed_in: TestClient, providers: Providers, account: Account
) -> None:
    source_id = uuid.UUID(add(signed_in, providers, FIRST, 2))
    settings = get_settings()
    off = settings.model_copy(update={"insight_jobs": False})
    with user_session(account[0]) as session:
        source = session.get_one(Source, source_id)
        assert not insights.enqueue_questions(session, account[0], source, off)
        # One that waits already is not queued twice.
        assert insights.enqueue_questions(session, account[0], source, settings)
        assert not insights.enqueue_questions(session, account[0], source, settings)
