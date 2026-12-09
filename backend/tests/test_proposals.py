"""Homework proposed after a session (M20-T5). Invented data only."""

import datetime
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import HomeworkItem, Job, Run, Segment, Source, Statement
from atlas.db.session import user_session
from atlas.insights import runner
from atlas.pipeline import queue, sources
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeExtractionModel
from atlas.settings import get_settings
from atlas.therapy import homework, proposals
from atlas.therapy.proposals import Turn
from tests.conftest import make_user
from tests.support import Builder, SourceBuilder
from tests.test_live_rows import soft_delete
from tests.test_review_pipeline import commit, start, status

API = "/api/v1"
WHEN = datetime.datetime(2026, 4, 2, 9, tzinfo=datetime.UTC)
MEANT = "I will message Dana before Friday."
SUGGESTED = "Could you try writing down one thing each evening?"
THERAPIST_TURN = f"That makes sense. {SUGGESTED} We can look at it together."


def _session(session: Session, user_id: uuid.UUID) -> SourceBuilder:
    """A session in which the owner says what they mean to do and the therapist
    suggests something."""
    built = Builder(session, user_id).source("An invented session", WHEN)
    built.say("self", "The week was long.")
    built.say("self", MEANT).kind = "intention"
    # The therapist's turn is a line of the transcript; nothing of it is a statement.
    turn = built.say("therapist", THERAPIST_TURN)
    session.delete(turn)
    session.flush()
    return built


def _payload(source_id: uuid.UUID) -> dict[str, Any]:
    return {"action": runner.ACTION, "kind": proposals.KIND, "source_id": str(source_id)}


def _propose(
    session: Session, user_id: uuid.UUID, source_id: uuid.UUID, providers: Providers
) -> Run | None:
    return runner.run(session, user_id, _payload(source_id), providers, get_settings())


def _items(session: Session) -> list[HomeworkItem]:
    session.expire_all()
    return list(session.scalars(select(HomeworkItem).order_by(HomeworkItem.origin)))


def _model(providers: Providers) -> FakeExtractionModel:
    model = providers.extraction
    assert isinstance(model, FakeExtractionModel)
    return model


# --- What is kept of a model's answer -------------------------------------------

TURNS = [Turn("T1", uuid.uuid4(), THERAPIST_TURN)]


@pytest.mark.parametrize(
    ("suggestion", "code"),
    [
        (
            {"turn": "T9", "quote": SUGGESTED, "text": "Write one thing down"},
            proposals.UNKNOWN_TURN,
        ),
        (
            {"turn": "T1", "quote": "Try a walk every morning.", "text": "Walk every morning"},
            proposals.NOT_AN_EXCERPT,
        ),
        ({"turn": "T1", "quote": "", "text": "Write one thing down"}, proposals.NOT_AN_EXCERPT),
        ({"turn": "T1", "quote": SUGGESTED, "text": "  "}, proposals.EMPTY),
        (
            {"turn": "T1", "quote": SUGGESTED, "text": "Double the dose of your sertraline"},
            "dosing_or_interaction_advice",
        ),
    ],
)
def test_a_suggestion_without_the_therapists_words_or_with_advice_is_dropped(
    suggestion: dict[str, Any], code: str
) -> None:
    assert proposals.check({"suggestions": [suggestion]}, TURNS) == ([], [code])


def test_a_suggestion_is_kept_with_the_place_of_the_therapists_words() -> None:
    answer = {
        "suggestions": [
            {"turn": "[t1]", "quote": SUGGESTED, "text": " Write down  one thing each evening "},
            "not a suggestion",
        ]
    }
    (kept,), dropped = proposals.check(answer, TURNS)

    assert dropped == []
    assert kept.text == "Write down one thing each evening"
    assert THERAPIST_TURN[kept.start : kept.end] == SUGGESTED
    assert proposals.check("nonsense", TURNS) == ([], [])
    many = {
        "suggestions": [{"turn": "T1", "quote": SUGGESTED, "text": f"Thing {n}"} for n in range(9)]
    }
    assert len(proposals.check(many, TURNS)[0]) == proposals.MAX_SUGGESTIONS


# --- The job --------------------------------------------------------------------


def test_a_session_proposes_what_the_owner_meant_to_do_and_what_the_therapist_suggested(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    built = _session(db, user_id)
    source_id = built.source.id

    run = _propose(db, user_id, source_id, providers)

    assert run is not None
    assert (run.kind, run.source_id, run.status) == (
        "insight.homework_proposals",
        None,
        "succeeded",
    )
    assert run.usage == {"intentions": 1, "suggestions": 1, "dropped": 0, "removed": 0}
    assert run.prompt_version == "homework_suggestions_v1"
    meant, suggested = _items(db)
    assert (meant.origin, meant.state, meant.text) == ("intention", "proposed", MEANT)
    statement = db.scalars(select(Statement).where(Statement.kind == "intention")).one()
    assert (meant.from_source_id, meant.from_statement_id) == (source_id, statement.id)
    assert (suggested.origin, suggested.state, suggested.text) == (
        "therapist",
        "proposed",
        SUGGESTED,
    )
    line = db.get(Segment, suggested.from_segment_id)
    assert line is not None and suggested.from_quote_start is not None
    assert line.text[suggested.from_quote_start : suggested.from_quote_end] == SUGGESTED
    assert suggested.from_statement_id is None
    # The model was shown the therapist's turns and nothing the owner said.
    (call,) = _model(providers).calls
    assert call.purpose == proposals.PURPOSE
    assert [turn["text"] for turn in call.context["therapist_turns"]] == [THERAPIST_TURN]
    assert MEANT not in call.user[0].text


def test_running_again_replaces_the_unanswered_proposals_and_keeps_one_run(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    source_id = _session(db, user_id).source.id
    first = _propose(db, user_id, source_id, providers)
    assert first is not None
    # Read now: the second run removes the first one's row.
    first_id = first.id
    counts = (len(_items(db)), db.scalar(select(func.count()).select_from(Run)))

    second = _propose(db, user_id, source_id, providers)

    assert second is not None and first_id != second.id
    assert counts == (len(_items(db)), db.scalar(select(func.count()).select_from(Run)))
    assert second.usage is not None and second.usage["removed"] == 2
    kinds = db.scalars(select(Run.id).where(Run.kind == "insight.homework_proposals")).all()
    assert kinds == [second.id]


def test_what_the_owner_took_or_refused_is_not_proposed_again(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    source_id = _session(db, user_id).source.id
    _propose(db, user_id, source_id, providers)
    meant, suggested = _items(db)
    homework.change(db, meant, state=homework.OPEN, text="Message Dana on Thursday")
    homework.change(db, suggested, state=homework.DROPPED)

    run = _propose(db, user_id, source_id, providers)

    # The one taken was reworded by the owner: its statement, not its words, says it is answered.
    assert run is not None
    assert run.usage == {"intentions": 0, "suggestions": 0, "dropped": 0, "removed": 0}
    assert sorted(item.state for item in _items(db)) == ["dropped", "open"]


def test_nothing_is_proposed_from_a_deleted_statement(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    source_id = _session(db, user_id).source.id
    statement = db.scalars(select(Statement).where(Statement.kind == "intention")).one()
    soft_delete(db, Statement, {statement.id})

    _propose(db, user_id, source_id, providers)

    assert [item.origin for item in _items(db)] == ["therapist"]


def test_a_proposal_is_hidden_once_its_statement_is_deleted_and_a_taken_item_stays(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    source_id = _session(db, user_id).source.id
    _propose(db, user_id, source_id, providers)
    assert [row.origin for row in homework.listing(db)] == ["intention", "therapist"] or [
        row.origin for row in homework.listing(db)
    ] == ["therapist", "intention"]
    statement = db.scalars(select(Statement).where(Statement.kind == "intention")).one()

    soft_delete(db, Statement, {statement.id})

    assert [row.origin for row in homework.listing(db)] == ["therapist"]
    assert [row.origin for row in homework.listing(db, homework.PROPOSED)] == ["therapist"]
    # Once the owner has taken it, it is theirs whatever happens to the statement.
    meant = next(item for item in _items(db) if item.origin == "intention")
    homework.change(db, meant, state=homework.OPEN)
    assert {row.origin for row in homework.listing(db)} == {"intention", "therapist"}


def test_with_no_therapist_turn_no_model_is_called(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    built = Builder(db, user_id).source("An invented session alone", WHEN)
    built.say("self", MEANT).kind = "intention"
    db.flush()

    run = _propose(db, user_id, built.source.id, providers)

    assert run is not None and run.model is None and run.prompt_version is None
    assert _model(providers).calls == []
    assert [item.origin for item in _items(db)] == ["intention"]


def test_a_source_that_is_gone_or_is_no_session_proposes_nothing(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    journal = Source(user_id=user_id, kind="journal", title="An invented entry", occurred_at=WHEN)
    db.add(journal)
    db.flush()

    assert _propose(db, user_id, journal.id, providers) is None
    assert _propose(db, user_id, uuid.uuid4(), providers) is None
    assert not runner.enqueue_proposals(db, user_id, journal, get_settings())


# --- When it runs ---------------------------------------------------------------


def test_a_committed_session_has_its_proposals_made_by_the_worker(providers: Providers) -> None:
    user_id = make_user()
    source_id = start(user_id, providers)

    assert status(user_id, source_id) == "ready"
    with user_session(user_id) as session:
        job = session.scalars(
            select(Job).where(
                Job.stage == queue.ITEM_STAGE, Job.payload["kind"].astext == proposals.KIND
            )
        ).one()
        assert (job.status, job.payload) == ("succeeded", _payload(source_id))
        run = session.scalars(select(Run).where(Run.kind == "insight.homework_proposals")).one()
        assert run.status == "succeeded"
        meant = session.scalar(
            select(func.count())
            .select_from(Statement)
            .where(Statement.kind == "intention", Statement.speaker_role == "self")
        )
        assert run.usage is not None and run.usage["intentions"] == meant
        assert all(item.state == "proposed" for item in _items(session))


def test_with_review_on_nothing_is_proposed_before_the_owner_commits(providers: Providers) -> None:
    user_id = make_user(review=True)
    source_id = start(user_id, providers)

    assert status(user_id, source_id) == "needs_review"
    with user_session(user_id) as session:
        assert _items(session) == []
        assert not runner.pending(session, proposals.KIND, (runner.SOURCE_KEY, source_id))
    assert not any(call.purpose == proposals.PURPOSE for call in _model(providers).calls)

    commit(user_id, providers, source_id)

    with user_session(user_id) as session:
        assert session.scalars(select(Run).where(Run.kind == "insight.homework_proposals")).one()


def test_switched_off_nothing_is_queued(db: Session, user_id: uuid.UUID) -> None:
    source = _session(db, user_id).source
    off = get_settings().model_copy(update={"insight_jobs": False})

    assert not runner.enqueue_proposals(db, user_id, source, off)
    assert runner.enqueue_proposals(db, user_id, source, get_settings())
    assert not runner.enqueue_proposals(db, user_id, source, get_settings())


def test_retracting_the_session_takes_its_unanswered_proposals_and_leaves_what_was_taken(
    user_id: uuid.UUID, providers: Providers
) -> None:
    with user_session(user_id) as session:
        source_id = _session(session, user_id).source.id
        _propose(session, user_id, source_id, providers)
        meant = next(item for item in _items(session) if item.origin == "intention")
        homework.change(session, meant, state=homework.OPEN)
    with user_session(user_id) as session:
        sources.retract(session, source_id)
    with user_session(user_id) as session:
        (kept,) = _items(session)
        assert (kept.origin, kept.state, kept.text) == ("intention", "open", MEANT)
        assert (kept.from_source_id, kept.from_statement_id) == (None, None)
        assert session.scalars(select(Run).where(Run.kind.like("insight.%"))).all() == []


# --- What the list shows --------------------------------------------------------


def test_a_proposal_says_where_it_came_from(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    with user_session(user_id) as session:
        source_id = _session(session, user_id).source.id
        _propose(session, user_id, source_id, providers)

    listed = signed_in.get(f"{API}/homework").json()["homework"]

    by_origin = {item["origin"]: item for item in listed}
    assert set(by_origin) == {"intention", "therapist"}
    for item in listed:
        assert item["state"] == "proposed"
        assert (item["from_source_id"], item["from_source_title"]) == (
            str(source_id),
            "An invented session",
        )
    assert by_origin["therapist"]["from_quote"] == SUGGESTED
    assert by_origin["therapist"]["from_segment_id"]
    assert by_origin["intention"]["from_quote"] is None

    taken = signed_in.patch(
        f"{API}/homework/{by_origin['therapist']['id']}", json={"state": "open"}
    ).json()
    assert (taken["state"], taken["from_quote"]) == ("open", SUGGESTED)
