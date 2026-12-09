"""The brief before a session (M20-T4). Invented data only."""

import datetime
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import (
    Edge,
    HomeworkItem,
    Insight,
    Job,
    Node,
    Run,
    Source,
    Statement,
    TherapyAppointment,
)
from atlas.db.session import user_session
from atlas.graph.store import load_graph
from atlas.insights import body, brief, runner
from atlas.insights.body import DERIVED, HOMEWORK, NODE, STATEMENT
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeExtractionModel
from atlas.settings import get_settings
from tests.conftest import run_pipeline
from tests.support import Builder, SourceBuilder, build_first_session
from tests.test_live_rows import soft_delete

API = "/api/v1"
UTC = datetime.UTC
SESSION_DAY = datetime.datetime(2026, 1, 5, 9, tzinfo=UTC)  # build_first_session
AFTER = datetime.datetime(2026, 1, 12, 20, tzinfo=UTC)
APPOINTMENT = datetime.datetime(2026, 1, 19, 14, tzinfo=UTC)


def _journal(
    builder: Builder, when: datetime.datetime, title: str = "An invented entry"
) -> SourceBuilder:
    built = builder.source(title, when)
    built.source.kind = "journal"
    builder.session.flush()
    return built


def _atlas(session: Session, user_id: uuid.UUID) -> Builder:
    """A session on 5 January, then two journal entries a week later."""
    builder = Builder(session, user_id)
    first = build_first_session(builder)
    first.source.status = "ready"
    entry = _journal(builder, AFTER)
    again = entry.say("self", "The dread was back before the planning meeting.")
    tired = entry.say("self", "I have been tired all week.")
    entry.link(again, entry.node("feeling", "dread"))
    entry.link(tired, entry.node("feeling", "tiredness"))
    later = _journal(builder, AFTER + datetime.timedelta(days=2), "Another invented entry")
    once_more = later.say("self", "Dread again on Sunday night.")
    later.link(once_more, later.node("feeling", "dread"))
    later.commit()
    return builder


def _appointment(
    session: Session, user_id: uuid.UUID, at: datetime.datetime = APPOINTMENT
) -> TherapyAppointment:
    row = TherapyAppointment(user_id=user_id, at=at)
    session.add(row)
    session.flush()
    return row


def _build(session: Session, user_id: uuid.UUID, row: TherapyAppointment) -> list[body.Paragraph]:
    now = datetime.datetime.now(UTC)
    return brief.build(session, load_graph(session), row, now)[1]


def _run(
    session: Session, user_id: uuid.UUID, row: TherapyAppointment, providers: Providers
) -> Run | None:
    payload = {"action": runner.ACTION, "kind": brief.KIND, "appointment_id": str(row.id)}
    return runner.run(session, user_id, payload, providers, get_settings())


def _section(paragraphs: list[body.Paragraph], section: str) -> list[body.Paragraph]:
    return [p for p in paragraphs if p.section == section]


# --- The period -----------------------------------------------------------------


def test_the_period_runs_from_the_last_session_to_the_appointment(
    db: Session, user_id: uuid.UUID
) -> None:
    _atlas(db, user_id)
    row = _appointment(db, user_id)
    now = datetime.datetime.now(UTC)

    span = brief.period(db, row, now)

    assert (span.start, span.end) == (SESSION_DAY, APPOINTMENT)
    assert span.last_session_id is not None
    # An appointment still ahead: the period ends now.
    ahead = _appointment(db, user_id, now + datetime.timedelta(days=3))
    assert brief.period(db, ahead, now).end == now


def test_with_no_earlier_session_the_brief_looks_four_weeks_back(
    db: Session, user_id: uuid.UUID
) -> None:
    row = _appointment(db, user_id)
    span = brief.period(db, row, datetime.datetime.now(UTC))
    assert (span.start, span.last_session_id) == (APPOINTMENT - brief.FALLBACK, None)


def test_the_appointments_own_recording_and_unready_sessions_are_not_the_last_session(
    db: Session, user_id: uuid.UUID
) -> None:
    builder = _atlas(db, user_id)
    waiting = builder.source("A session still waiting", AFTER)
    waiting.source.status = "needs_review"
    own = builder.source(
        "The session of the appointment", APPOINTMENT - datetime.timedelta(hours=1)
    )
    own.source.status = "ready"
    row = _appointment(db, user_id)
    row.source_id = own.source.id
    db.flush()

    assert brief.period(db, row, datetime.datetime.now(UTC)).start == SESSION_DAY


# --- What it holds --------------------------------------------------------------


def test_what_came_up_is_the_owners_own_words_since_the_last_session(
    db: Session, user_id: uuid.UUID
) -> None:
    builder = _atlas(db, user_id)

    since = _section(_build(db, user_id, _appointment(db, user_id)), brief.SINCE)

    # Most-touched first. Nothing from the session itself: its concepts are not "since".
    assert [p.text for p in since] == [
        "“dread” came up twice.",
        "“tiredness” came up once.",
    ]
    dread = since[0]
    assert dread.cited[0] == body.Ref(NODE, builder.nodes["dread"].id)
    quoted = [ref.id for ref in dread.cited[1:]]
    said = {s.id: s for s in db.scalars(select(Statement))}
    assert [said[i].text for i in quoted] == [
        "Dread again on Sunday night.",
        "The dread was back before the planning meeting.",
    ]
    assert all(ref.kind == STATEMENT for ref in dread.cited[1:])
    assert all(p.label is None for p in since)


def test_what_was_said_after_the_appointment_or_by_someone_else_is_left_out(
    db: Session, user_id: uuid.UUID
) -> None:
    builder = _atlas(db, user_id)
    late = _journal(builder, APPOINTMENT + datetime.timedelta(days=1), "A later invented entry")
    late.link(late.say("self", "I felt relief afterwards."), late.node("feeling", "relief"))
    other = _journal(builder, AFTER, "An invented letter")
    other.link(other.say("therapist", "You seem lighter."), other.node("feeling", "lightness"))
    late.commit()

    since = _section(_build(db, user_id, _appointment(db, user_id)), brief.SINCE)

    assert not any("relief" in p.text or "lightness" in p.text for p in since)


def test_a_concept_that_is_a_guess_is_worded_and_labelled_as_one(
    db: Session, user_id: uuid.UUID
) -> None:
    builder = _atlas(db, user_id)
    builder.nodes["tiredness"].status = "hypothesis"
    db.flush()

    since = _section(_build(db, user_id, _appointment(db, user_id)), brief.SINCE)

    guess = next(p for p in since if "tiredness" in p.text)
    assert guess.label == "hypothesis"
    assert guess.text == "A guess from what was said: “tiredness” came up once."


def _derived(
    session: Session, user_id: uuid.UUID, builder: Builder, name: str, found: datetime.datetime
) -> Node:
    run = Run(user_id=user_id, kind="analysis.tensions", pipeline_version=1, status="succeeded")
    session.add(run)
    session.flush()
    node = Node(
        user_id=user_id,
        type="tension",
        name=name,
        normalized_name=name,
        status="hypothesis",
        noticed_by=["ai"],
        schema_version=1,
        run_id=run.id,
        created_at=found,
    )
    session.add(node)
    session.flush()
    session.add(
        Edge(
            user_id=user_id,
            type="BETWEEN",
            from_node_id=node.id,
            to_node_id=builder.nodes["dread"].id,
            status="hypothesis",
            noticed_by=["ai"],
            run_id=run.id,
        )
    )
    session.flush()
    return node


def test_what_the_atlas_found_since_then_is_a_guess_and_says_so(
    db: Session, user_id: uuid.UUID
) -> None:
    builder = _atlas(db, user_id)
    new = _derived(db, user_id, builder, "wanting rest and fearing it", AFTER)
    _derived(
        db, user_id, builder, "an older invented tension", SESSION_DAY - datetime.timedelta(days=30)
    )

    found = _section(_build(db, user_id, _appointment(db, user_id)), brief.FOUND)

    (line,) = found
    assert line.text == "A possible tension, a guess: wanting rest and fearing it."
    assert (line.label, line.cited) == ("hypothesis", (body.Ref(DERIVED, new.id),))


def test_open_homework_is_in_the_brief_and_the_rest_is_not(db: Session, user_id: uuid.UUID) -> None:
    _atlas(db, user_id)
    kept = HomeworkItem(user_id=user_id, text="Write down one thing each evening", state="open")
    db.add_all(
        [
            kept,
            HomeworkItem(user_id=user_id, text="An invented proposal", state="proposed"),
            HomeworkItem(
                user_id=user_id,
                text="An invented finished thing",
                state="done",
                done_at=datetime.datetime.now(UTC),
            ),
        ]
    )
    db.flush()

    to_do = _section(_build(db, user_id, _appointment(db, user_id)), brief.TO_DO)

    assert [(p.text, p.cited) for p in to_do] == [
        ("Write down one thing each evening", (body.Ref(HOMEWORK, kept.id),))
    ]


def test_nothing_deleted_reaches_a_brief(db: Session, user_id: uuid.UUID) -> None:
    builder = _atlas(db, user_id)
    _derived(db, user_id, builder, "wanting rest and fearing it", AFTER)
    soft_delete(db, Node, {builder.nodes["dread"].id})
    gone = db.scalars(
        select(Statement).where(Statement.text == "I have been tired all week.")
    ).one()
    soft_delete(db, Statement, {gone.id})

    paragraphs = _build(db, user_id, _appointment(db, user_id))

    # The deleted concept, the tension that rested on it, and the deleted statement's concept.
    assert paragraphs == []


# --- The job --------------------------------------------------------------------


def test_the_job_stores_the_brief_on_its_appointment_and_calls_no_model(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    _atlas(db, user_id)
    row = _appointment(db, user_id)

    run = _run(db, user_id, row, providers)

    assert run is not None
    assert (run.kind, run.source_id, run.model, run.status) == (
        "insight.session_brief",
        None,
        None,
        "succeeded",
    )
    assert run.usage == {"paragraphs": 2, "stored": 1, "replaced": 0}
    insight = db.get(Insight, row.brief_insight_id)
    assert insight is not None
    assert (insight.kind, insight.source_id, insight.run_id) == ("session_brief", None, run.id)
    assert (insight.period_from, insight.period_to) == (SESSION_DAY, APPOINTMENT)
    assert row.brief_built_at is not None
    assert all(p.cited for p in body.from_json(insight.body))
    model = providers.extraction
    assert isinstance(model, FakeExtractionModel) and model.calls == []


def test_building_again_replaces_the_brief_and_leaves_the_owners_text(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    _atlas(db, user_id)
    row = _appointment(db, user_id)
    row.brief_text = "My own invented brief."
    row.brief_edited_at = datetime.datetime.now(UTC)
    first = _run(db, user_id, row, providers)
    counts = (
        db.scalar(select(func.count()).select_from(Insight)),
        db.scalar(select(func.count()).select_from(Run)),
    )

    second = _run(db, user_id, row, providers)

    assert first is not None and second is not None and first.id != second.id
    assert counts == (
        db.scalar(select(func.count()).select_from(Insight)),
        db.scalar(select(func.count()).select_from(Run)),
    )
    insight = db.get(Insight, row.brief_insight_id)
    assert insight is not None and insight.run_id == second.id
    assert row.brief_text == "My own invented brief."


def test_with_nothing_to_say_nothing_is_stored_but_the_build_is_remembered(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    row = _appointment(db, user_id)

    run = _run(db, user_id, row, providers)

    assert run is not None and run.usage == {"paragraphs": 0, "stored": 0, "replaced": 0}
    assert row.brief_insight_id is None and row.brief_built_at is not None
    assert db.scalars(select(Insight)).all() == []


def test_an_appointment_that_is_gone_gets_no_brief(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    payload = {"action": runner.ACTION, "kind": brief.KIND, "appointment_id": str(uuid.uuid4())}
    assert runner.run(db, user_id, payload, providers, get_settings()) is None


# --- The routes -----------------------------------------------------------------


def _made(user_id: uuid.UUID, at: datetime.datetime = APPOINTMENT) -> uuid.UUID:
    with user_session(user_id) as session:
        _atlas(session, user_id)
        return _appointment(session, user_id, at).id


def _get(client: TestClient, appointment_id: uuid.UUID) -> dict[str, Any]:
    response = client.get(f"{API}/therapy/brief", params={"appointment_id": str(appointment_id)})
    assert response.status_code == 200
    found: dict[str, Any] = response.json()
    return found


def test_the_brief_needs_sign_in_and_the_csrf_token(
    client: TestClient, signed_in: TestClient
) -> None:
    ask = {"appointment_id": str(uuid.uuid4())}
    del signed_in.headers["x-csrf-token"]
    assert signed_in.post(f"{API}/therapy/brief", json=ask).status_code == 403
    assert signed_in.put(f"{API}/therapy/brief", json={**ask, "text": "x"}).status_code == 403
    signed_in.cookies.clear()
    assert client.get(f"{API}/therapy/brief").status_code == 401


def test_a_brief_is_asked_for_built_by_the_worker_and_read_with_its_sources(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    appointment_id = _made(account[0])
    before = _get(signed_in, appointment_id)
    assert (before["built"], before["built_at"], before["pending"], before["text"]) == (
        None,
        None,
        False,
        None,
    )

    asked = signed_in.post(f"{API}/therapy/brief", json={"appointment_id": str(appointment_id)})
    again = signed_in.post(f"{API}/therapy/brief", json={"appointment_id": str(appointment_id)})

    assert asked.status_code == again.status_code == 202
    assert asked.json()["pending"] is True
    with user_session(account[0]) as session:
        waiting = session.scalars(select(Job).where(Job.status == "queued")).all()
        assert len(waiting) == 1
    run_pipeline(providers)
    found = _get(signed_in, appointment_id)
    assert found["pending"] is False and found["built_at"] is not None
    built = found["built"]
    assert (built["kind"], built["model"], built["held_back"]) == ("session_brief", None, 0)
    first = built["paragraphs"][0]
    assert (first["section"], first["label"]) == ("since", None)
    assert [c["kind"] for c in first["cited"]] == ["node", "statement", "statement"]
    assert first["cited"][0]["text"] == "dread"
    assert first["cited"][1]["text"] == "Dread again on Sunday night."
    assert first["cited"][1]["speaker_role"] == "self"


def test_a_line_is_held_back_once_what_it_rests_on_is_deleted(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    appointment_id = _made(user_id)
    signed_in.post(f"{API}/therapy/brief", json={"appointment_id": str(appointment_id)})
    run_pipeline(providers)
    with user_session(user_id) as session:
        tired = session.scalars(select(Node).where(Node.name == "tiredness")).one()
        soft_delete(session, Node, {tired.id})

    built = _get(signed_in, appointment_id)["built"]

    assert built["held_back"] == 1
    assert [p["cited"][0]["text"] for p in built["paragraphs"]] == ["dread"]
    assert "tiredness" not in str(built)


def test_the_owners_own_version_is_kept_and_can_be_put_aside(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    appointment_id = _made(account[0])
    ask = {"appointment_id": str(appointment_id)}

    saved = signed_in.put(f"{API}/therapy/brief", json={**ask, "text": "My own invented brief.\n"})

    assert saved.status_code == 200
    assert saved.json()["text"] == "My own invented brief.\n" and saved.json()["edited_at"]
    # Building does not touch it.
    signed_in.post(f"{API}/therapy/brief", json=ask)
    run_pipeline(providers)
    found = _get(signed_in, appointment_id)
    assert found["text"] == "My own invented brief.\n" and found["built"] is not None
    aside = signed_in.put(f"{API}/therapy/brief", json={**ask, "text": None})
    assert (aside.json()["text"], aside.json()["edited_at"]) == (None, None)
    long = signed_in.put(f"{API}/therapy/brief", json={**ask, "text": "x" * 20001})
    assert (long.status_code, long.json()["error"]["code"]) == (422, "brief_too_long")


def test_without_a_named_appointment_the_next_one_is_meant(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    none = signed_in.get(f"{API}/therapy/brief")
    assert (none.status_code, none.json()["error"]["code"]) == (404, "no_appointment")
    now = datetime.datetime.now(UTC)
    with user_session(account[0]) as session:
        _appointment(session, account[0], now - datetime.timedelta(days=3))
        far = _appointment(session, account[0], now + datetime.timedelta(days=40)).id
        _appointment(session, account[0], now + datetime.timedelta(days=90))

    assert signed_in.get(f"{API}/therapy/brief").json()["appointment"]["id"] == str(far)


def test_deleting_the_appointment_removes_its_brief_and_the_run(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    appointment_id = _made(user_id)
    signed_in.post(f"{API}/therapy/brief", json={"appointment_id": str(appointment_id)})
    run_pipeline(providers)

    assert signed_in.delete(f"{API}/therapy/appointments/{appointment_id}").status_code == 204

    with user_session(user_id) as session:
        assert session.scalars(select(Insight)).all() == []
        assert session.scalars(select(Run).where(Run.kind.like("insight.%"))).all() == []
        assert session.scalars(select(Source)).first() is not None


def test_another_users_appointment_has_no_brief_to_read_or_build(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    theirs = _made(other_user_id)
    ask = {"appointment_id": str(theirs)}

    assert signed_in.get(f"{API}/therapy/brief", params=ask).status_code == 404
    assert signed_in.post(f"{API}/therapy/brief", json=ask).status_code == 404
    assert signed_in.put(f"{API}/therapy/brief", json={**ask, "text": "x"}).status_code == 404
