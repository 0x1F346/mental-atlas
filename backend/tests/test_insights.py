"""Insights and the post-session summary (M20-T3). Invented data only."""

import datetime
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from atlas.db.models import Insight, Job, ProviderCall, Run, Source, Statement
from atlas.db.session import user_session
from atlas.insights import body, runner, summary
from atlas.insights.body import STATEMENT, Paragraph, Ref
from atlas.insights.summary import Shown
from atlas.pipeline import queue, sources
from atlas.providers.base import Providers, ToolCall
from atlas.providers.fakes import FakeExtractionModel
from atlas.settings import get_settings
from tests.conftest import make_user, run_pipeline
from tests.support import Builder, build_first_session
from tests.test_live_rows import soft_delete
from tests.test_review_pipeline import commit, start, status

API = "/api/v1"
WHEN = datetime.datetime(2026, 4, 2, 9, tzinfo=datetime.UTC)


def _session_source(session: Session, user_id: uuid.UUID) -> uuid.UUID:
    return build_first_session(Builder(session, user_id)).source.id


def _payload(source_id: uuid.UUID) -> dict[str, Any]:
    return {"action": runner.ACTION, "kind": summary.KIND, "source_id": str(source_id)}


def _write(
    session: Session, user_id: uuid.UUID, source_id: uuid.UUID, providers: Providers
) -> Run | None:
    return runner.run(session, user_id, _payload(source_id), providers, get_settings())


def _insights(session: Session) -> list[Insight]:
    return list(session.scalars(select(Insight).order_by(Insight.created_at, Insight.id)))


def _insight_runs(session: Session) -> list[Run]:
    return list(session.scalars(select(Run).where(Run.kind == "insight.session_summary")))


def _model(providers: Providers) -> FakeExtractionModel:
    model = providers.extraction
    assert isinstance(model, FakeExtractionModel)
    return model


def _answer(providers: Providers, paragraphs: list[dict[str, Any]]) -> None:
    """Script what the model says, whatever it is shown."""
    _model(providers).handlers[summary.PURPOSE] = lambda request: {"paragraphs": paragraphs}


# --- What may be stored ---------------------------------------------------------


def test_the_table_refuses_an_insight_that_cites_nothing(db: Session, user_id: uuid.UUID) -> None:
    run = Run(user_id=user_id, kind="insight.session_brief", pipeline_version=1)
    db.add(run)
    db.flush()
    db.add(
        Insight(
            user_id=user_id,
            kind="session_brief",
            body={"paragraphs": [{"text": "Invented.", "cited": []}]},
            cited=[],
            run_id=run.id,
        )
    )
    with pytest.raises(IntegrityError, match="ck_insights_cited"):
        db.flush()


def test_a_paragraph_without_a_citation_is_refused_and_nothing_is_stored_empty(
    db: Session, user_id: uuid.UUID
) -> None:
    run = Run(user_id=user_id, kind="insight.session_brief", pipeline_version=1)
    db.add(run)
    db.flush()
    with pytest.raises(ValueError, match="must cite"):
        body.store(db, user_id, run, "session_brief", [Paragraph("Invented.", ())])
    with pytest.raises(ValueError, match="needs words"):
        body.store(
            db, user_id, run, "session_brief", [Paragraph("  ", (Ref(STATEMENT, uuid.uuid4()),))]
        )
    assert body.store(db, user_id, run, "session_brief", []) is None
    assert _insights(db) == []


def test_a_body_reads_back_as_it_was_written() -> None:
    first, second = Ref(STATEMENT, uuid.uuid4()), Ref(body.NODE, uuid.uuid4())
    paragraphs = [
        Paragraph("One.", (first, second), section="since", label="hypothesis"),
        Paragraph("Two.", (first,)),
    ]
    assert body.from_json(body.to_json(paragraphs)) == paragraphs
    assert body.all_cited(paragraphs) == [first, second]


# --- What is kept of a model's answer -------------------------------------------

SHOWN = [
    Shown("S1", uuid.uuid4(), "self", "report", "I slept badly all week."),
    Shown("S2", uuid.uuid4(), "therapist", "observation", "It sounds like you are worn down."),
]


@pytest.mark.parametrize(
    ("paragraph", "code"),
    [
        ({"text": "You talked about sleeping badly.", "cites": []}, summary.NO_CITATION),
        ({"text": "You talked about sleeping badly."}, summary.NO_CITATION),
        ({"text": "You talked about sleeping badly.", "cites": ["S9"]}, summary.UNKNOWN_CITATION),
        ({"text": "You slept badly [S1].", "cites": ["S1"]}, summary.HANDLE_IN_TEXT),
        ({"text": "  ", "cites": ["S1"]}, summary.EMPTY),
        # A therapist's remark worded as a plain fact about the owner.
        ({"text": "You are worn down.", "cites": ["S2"]}, summary.NOT_ATTRIBUTED),
        ({"text": "You have clinical depression.", "cites": ["S1"]}, "diagnostic_language"),
    ],
)
def test_a_paragraph_that_breaks_a_rule_is_dropped(paragraph: dict[str, Any], code: str) -> None:
    written = summary.check({"paragraphs": [paragraph]}, SHOWN)
    assert (written.paragraphs, written.dropped) == ([], [code])


def test_paragraphs_that_pass_are_kept_with_the_statements_they_cite() -> None:
    written = summary.check(
        {
            "paragraphs": [
                {"text": "You talked  about sleeping badly.", "cites": ["s1", "[S1]"]},
                {"text": "Your therapist observed that you seem worn down.", "cites": ["S2", "S1"]},
                "not a paragraph",
            ]
        },
        SHOWN,
    )
    assert written.dropped == []
    assert [p.text for p in written.paragraphs] == [
        "You talked about sleeping badly.",
        "Your therapist observed that you seem worn down.",
    ]
    assert written.paragraphs[0].cited == (Ref(STATEMENT, SHOWN[0].id),)
    assert written.paragraphs[1].cited == (Ref(STATEMENT, SHOWN[1].id), Ref(STATEMENT, SHOWN[0].id))


def test_an_answer_that_is_not_one_keeps_nothing_and_long_ones_are_cut() -> None:
    assert summary.check("nonsense", SHOWN).paragraphs == []
    assert summary.check({"paragraphs": "nonsense"}, SHOWN).paragraphs == []
    many = {"paragraphs": [{"text": f"You said thing {n}.", "cites": ["S1"]} for n in range(20)]}
    assert len(summary.check(many, SHOWN).paragraphs) == summary.MAX_PARAGRAPHS


# --- The job ---------------------------------------------------------------------


def test_the_job_writes_a_summary_that_cites_only_the_sessions_statements(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    source_id = _session_source(db, user_id)
    other = Builder(db, user_id).source("Another invented session", WHEN)
    other.say("self", "Something said elsewhere.")

    run = _write(db, user_id, source_id, providers)

    assert run is not None
    assert (run.kind, run.source_id, run.status) == ("insight.session_summary", None, "succeeded")
    assert run.prompt_version == "session_summary_v1" and run.model
    assert run.usage == {"paragraphs": 2, "dropped": 0, "stored": 1, "replaced": 0}
    (insight,) = _insights(db)
    assert (insight.kind, insight.source_id, insight.run_id) == (
        "session_summary",
        source_id,
        run.id,
    )
    own = set(db.scalars(select(Statement.id).where(Statement.source_id == source_id)))
    paragraphs = body.from_json(insight.body)
    assert paragraphs and all(p.cited for p in paragraphs)
    assert {ref.id for p in paragraphs for ref in p.cited} == own
    assert {uuid.UUID(ref["id"]) for ref in insight.cited} == own
    # The model was shown this session's statements and no other's.
    (call,) = _model(providers).calls
    assert call.purpose == summary.PURPOSE
    assert len(call.context["shown"]) == 3
    assert "Something said elsewhere." not in call.user[0].text


def test_writing_again_replaces_the_summary_and_the_run_that_wrote_it(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    source_id = _session_source(db, user_id)
    first = _write(db, user_id, source_id, providers)
    second = _write(db, user_id, source_id, providers)

    assert first is not None and second is not None and first.id != second.id
    assert [run.id for run in _insight_runs(db)] == [second.id]
    (insight,) = _insights(db)
    assert insight.run_id == second.id
    assert second.usage is not None and second.usage["replaced"] == 1


def test_only_live_statements_are_shown_to_the_model(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    source_id = _session_source(db, user_id)
    observed = db.scalars(select(Statement).where(Statement.speaker_role == "therapist")).one()
    gone_text, gone_id = observed.text, observed.id
    soft_delete(db, Statement, {gone_id})

    _write(db, user_id, source_id, providers)

    (call,) = _model(providers).calls
    assert [s["role"] for s in call.context["shown"]] == ["self", "self"]
    assert gone_text not in call.user[0].text
    (insight,) = _insights(db)
    assert str(gone_id) not in {ref["id"] for ref in insight.cited}


def test_nothing_is_asked_and_nothing_stored_for_a_session_with_no_statements(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    empty = Builder(db, user_id).source("An invented empty session", WHEN).source.id

    run = _write(db, user_id, empty, providers)

    assert run is not None and run.model is None
    assert run.usage == {"paragraphs": 0, "dropped": 0, "stored": 0, "replaced": 0}
    assert _model(providers).calls == [] and _insights(db) == []


def test_what_the_model_gets_wrong_is_dropped_and_what_is_left_is_stored(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    source_id = _session_source(db, user_id)
    _answer(
        providers,
        [
            {"text": "You talked about a review at work.", "cites": ["S1"]},
            {"text": "You expect to be found out.", "cites": ["S2"]},  # The therapist's, unnamed.
            {"text": "You went quiet afterwards.", "cites": []},
        ],
    )

    run = _write(db, user_id, source_id, providers)

    assert run is not None
    assert run.usage == {"paragraphs": 1, "dropped": 2, "stored": 1, "replaced": 0}
    (insight,) = _insights(db)
    assert [p.text for p in body.from_json(insight.body)] == ["You talked about a review at work."]


def test_an_answer_with_nothing_left_removes_the_earlier_summary(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    source_id = _session_source(db, user_id)
    _write(db, user_id, source_id, providers)
    _answer(providers, [{"text": "You went quiet afterwards.", "cites": []}])

    run = _write(db, user_id, source_id, providers)

    assert run is not None and run.usage is not None and run.usage["stored"] == 0
    assert _insights(db) == []
    assert [r.id for r in _insight_runs(db)] == [run.id]


def test_a_source_that_is_gone_or_is_no_session_gets_no_summary(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    journal = Source(user_id=user_id, kind="journal", title="An invented entry", occurred_at=WHEN)
    db.add(journal)
    db.flush()

    assert _write(db, user_id, journal.id, providers) is None
    assert _write(db, user_id, uuid.uuid4(), providers) is None
    assert _insight_runs(db) == []
    with pytest.raises(runner.UnknownInsight):
        runner.run(db, user_id, {"action": runner.ACTION, "kind": "x"}, providers, get_settings())


# --- When it is queued ----------------------------------------------------------


def test_one_job_waits_for_a_session_and_none_for_anything_else(
    db: Session, user_id: uuid.UUID
) -> None:
    settings = get_settings()
    session_source = db.get(Source, _session_source(db, user_id))
    journal = Source(user_id=user_id, kind="journal", title="An invented entry", occurred_at=WHEN)
    db.add(journal)
    db.flush()
    assert session_source is not None
    subject = (runner.SOURCE_KEY, session_source.id)

    assert not runner.pending(db, summary.KIND, subject)
    assert runner.enqueue_summary(db, user_id, session_source, settings)
    assert not runner.enqueue_summary(db, user_id, session_source, settings)
    assert not runner.enqueue_summary(db, user_id, journal, settings, asked=True)
    assert runner.pending(db, summary.KIND, subject)
    waiting = db.scalars(select(Job).where(Job.status == "queued")).all()
    assert [job.payload for job in waiting] == [_payload(session_source.id)]


def test_switched_off_only_the_owners_asking_queues_it(db: Session, user_id: uuid.UUID) -> None:
    off = get_settings().model_copy(update={"insight_jobs": False})
    source = db.get(Source, _session_source(db, user_id))
    assert source is not None

    assert not runner.enqueue_summary(db, user_id, source, off)
    assert runner.enqueue_summary(db, user_id, source, off, asked=True)


def test_a_committed_session_gets_its_summary_from_the_worker(providers: Providers) -> None:
    user_id = make_user()
    source_id = start(user_id, providers)

    assert status(user_id, source_id) == "ready"
    with user_session(user_id) as session:
        (insight,) = _insights(session)
        assert (insight.kind, insight.source_id) == ("session_summary", source_id)
        (run,) = _insight_runs(session)
        assert run.status == "succeeded"
        job = session.scalars(
            select(Job).where(
                Job.stage == queue.ITEM_STAGE,
                Job.payload["action"].astext == runner.ACTION,
                Job.payload[runner.KIND_KEY].astext == summary.KIND,
            )
        ).one()
        assert job.status == "succeeded"
        # What the call used is kept under the run, and is not on the session's own bill.
        calls = session.scalars(select(ProviderCall).where(ProviderCall.run_id == run.id)).all()
        assert [(call.purpose, call.source_id) for call in calls] == [(summary.PURPOSE, None)]


def test_with_review_on_no_summary_is_written_before_the_owner_commits(
    providers: Providers,
) -> None:
    user_id = make_user(review=True)
    source_id = start(user_id, providers)

    assert status(user_id, source_id) == "needs_review"
    with user_session(user_id) as session:
        assert _insights(session) == [] and _insight_runs(session) == []
        assert not runner.pending(session, summary.KIND, (runner.SOURCE_KEY, source_id))
    assert not any(call.purpose == summary.PURPOSE for call in _model(providers).calls)

    commit(user_id, providers, source_id)

    with user_session(user_id) as session:
        (insight,) = _insights(session)
        assert insight.source_id == source_id


def test_retracting_the_session_removes_its_summary_and_the_run(
    user_id: uuid.UUID, providers: Providers
) -> None:
    with user_session(user_id) as session:
        source_id = _session_source(session, user_id)
        _write(session, user_id, source_id, providers)
    with user_session(user_id) as session:
        sources.retract(session, source_id)
    with user_session(user_id) as session:
        assert _insights(session) == [] and _insight_runs(session) == []


# --- Reading it -------------------------------------------------------------------


def _written(user_id: uuid.UUID, providers: Providers) -> uuid.UUID:
    with user_session(user_id) as session:
        source_id = _session_source(session, user_id)
        _write(session, user_id, source_id, providers)
        return source_id


def test_it_needs_sign_in_and_the_csrf_token(client: TestClient, signed_in: TestClient) -> None:
    source_id = uuid.uuid4()
    del signed_in.headers["x-csrf-token"]
    assert signed_in.post(f"{API}/sources/{source_id}/summary").status_code == 403
    signed_in.cookies.clear()
    assert client.get(f"{API}/sources/{source_id}/summary").status_code == 401
    assert client.get(f"{API}/insights").status_code == 401


def test_a_summary_is_read_with_what_each_paragraph_rests_on(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    source_id = _written(account[0], providers)

    state = signed_in.get(f"{API}/sources/{source_id}/summary").json()

    assert state["pending"] is False
    found = state["summary"]
    assert (found["kind"], found["source_id"], found["held_back"]) == (
        "session_summary",
        str(source_id),
        0,
    )
    assert found["model"]
    assert len(found["paragraphs"]) == 2
    for paragraph in found["paragraphs"]:
        assert paragraph["text"] and paragraph["cited"]
        for cited in paragraph["cited"]:
            assert cited["kind"] == "statement" and cited["text"]
            assert cited["source_id"] == str(source_id) and cited["segment_id"]
    roles = [{c["speaker_role"] for c in p["cited"]} for p in found["paragraphs"]]
    assert roles == [{"self"}, {"therapist"}]
    assert "therapist" in found["paragraphs"][1]["text"].lower()
    listed = signed_in.get(f"{API}/insights", params={"kind": "session_summary"}).json()
    assert [item["id"] for item in listed] == [found["id"]]
    assert signed_in.get(f"{API}/insights/{found['id']}").json() == found
    assert signed_in.get(f"{API}/insights/{uuid.uuid4()}").status_code == 404


def test_a_paragraph_is_held_back_as_soon_as_something_it_cites_is_deleted(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    source_id = _written(user_id, providers)
    with user_session(user_id) as session:
        observed = session.scalars(
            select(Statement).where(Statement.speaker_role == "therapist")
        ).one()
        gone = observed.quote
        soft_delete(session, Statement, {observed.id})

    found = signed_in.get(f"{API}/sources/{source_id}/summary").json()["summary"]

    assert found["held_back"] == 1
    assert len(found["paragraphs"]) == 1
    assert gone not in str(found)


def test_asking_again_queues_the_job_and_says_it_is_pending(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    with user_session(user_id) as session:
        source_id = _session_source(session, user_id)
    assert signed_in.get(f"{API}/sources/{source_id}/summary").json() == {
        "summary": None,
        "pending": False,
    }

    asked = signed_in.post(f"{API}/sources/{source_id}/summary")
    again = signed_in.post(f"{API}/sources/{source_id}/summary")

    assert asked.status_code == again.status_code == 202
    assert asked.json() == {"summary": None, "pending": True}
    with user_session(user_id) as session:
        waiting = session.scalars(select(Job).where(Job.status == "queued")).all()
        assert [job.payload for job in waiting] == [_payload(source_id)]
    run_pipeline(providers)
    state = signed_in.get(f"{API}/sources/{source_id}/summary").json()
    assert state["pending"] is False and len(state["summary"]["paragraphs"]) == 2


def test_only_a_session_has_a_summary_and_only_its_owner_sees_it(
    signed_in: TestClient,
    account: tuple[uuid.UUID, str],
    other_user_id: uuid.UUID,
    providers: Providers,
) -> None:
    with user_session(account[0]) as session:
        journal = Source(
            user_id=account[0], kind="journal", title="An invented entry", occurred_at=WHEN
        )
        session.add(journal)
        session.flush()
        journal_id = journal.id
    theirs = _written(other_user_id, providers)

    refused = signed_in.get(f"{API}/sources/{journal_id}/summary")
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "not_a_session")
    assert signed_in.post(f"{API}/sources/{journal_id}/summary").status_code == 422
    assert signed_in.get(f"{API}/sources/{theirs}/summary").status_code == 404
    assert signed_in.post(f"{API}/sources/{theirs}/summary").status_code == 404
    assert signed_in.get(f"{API}/insights").json() == []


def test_the_fake_never_puts_a_sessions_words_in_a_summary(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    """The stand-in model writes from who spoke and what kind of statement it was."""
    source_id = _session_source(db, user_id)
    _write(db, user_id, source_id, providers)
    (insight,) = _insights(db)
    said = set(db.scalars(select(Statement.text).where(Statement.source_id == source_id)))
    written = " ".join(p.text for p in body.from_json(insight.body))
    assert not any(text in written for text in said)
    assert isinstance(_model(providers).calls[0], ToolCall)
