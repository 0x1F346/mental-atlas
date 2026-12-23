"""Weekly and monthly reviews (M28-T2 to T4; plan v2 section 9.12). Invented data only."""

import datetime
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from atlas.db.models import (
    Edge,
    Experiment,
    Insight,
    Node,
    Practice,
    PracticeSession,
    Run,
    Schedule,
    Statement,
)
from atlas.db.session import user_session
from atlas.graph.store import load_graph
from atlas.insights import body, brief, review, runner
from atlas.insights.body import DERIVED, NODE, STATEMENT
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeExtractionModel
from atlas.schedule import scheduler
from atlas.settings import get_settings
from tests.conftest import run_pipeline
from tests.support import Builder, SourceBuilder
from tests.test_live_rows import soft_delete

API = "/api/v1"
UTC = datetime.UTC


def _now() -> datetime.datetime:
    return datetime.datetime.now(UTC)


def _days_ago(days: float) -> datetime.datetime:
    return _now() - datetime.timedelta(days=days)


def _entry(
    builder: Builder, when: datetime.datetime, title: str, kind: str = "journal"
) -> SourceBuilder:
    built = builder.source(title, when)
    built.source.kind = kind
    built.source.status = "ready"
    builder.session.flush()
    return built


def _atlas(session: Session, user_id: uuid.UUID) -> Builder:
    """Something said three weeks ago, then two journal entries in the last week."""
    builder = Builder(session, user_id)
    old = _entry(builder, _days_ago(21), "An older invented entry")
    old.link(old.say("self", "I felt dread before the review."), old.node("feeling", "dread"))
    first = _entry(builder, _days_ago(3), "An invented entry")
    again = first.say("self", "The dread was back before the planning meeting.")
    tired = first.say("self", "I have been tired all week.")
    first.link(again, first.node("feeling", "dread"))
    first.link(tired, first.node("feeling", "tiredness"))
    second = _entry(builder, _days_ago(1), "Another invented entry")
    second.link(second.say("self", "Dread again on Sunday night."), second.node("feeling", "dread"))
    second.commit()
    return builder


def _tension(
    session: Session, user_id: uuid.UUID, about: Node, name: str, found: datetime.datetime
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
            to_node_id=about.id,
            status="hypothesis",
            noticed_by=["ai"],
            run_id=run.id,
        )
    )
    session.flush()
    return node


def _build(session: Session, kind: str = review.WEEKLY) -> list[body.Paragraph]:
    return review.build(session, load_graph(session), kind, _now())[1]


def _section(paragraphs: list[body.Paragraph], section: str) -> list[body.Paragraph]:
    return [p for p in paragraphs if p.section == section]


def _run(session: Session, user_id: uuid.UUID, providers: Providers, kind: str) -> Run | None:
    payload = {"action": runner.ACTION, "kind": kind}
    return runner.run(session, user_id, payload, providers, get_settings())


# --- The exit condition -----------------------------------------------------------


def test_a_weekly_review_is_produced_on_schedule_and_every_paragraph_is_cited(
    user_id: uuid.UUID, providers: Providers
) -> None:
    """M28's exit condition: "A weekly review is produced on schedule from invented
    data, and every paragraph in it is cited." """
    with user_session(user_id) as session:
        builder = _atlas(session, user_id)
        _tension(
            session, user_id, builder.nodes["dread"], "wanting rest and fearing it", _days_ago(2)
        )
        scheduler.ensure(session, user_id)
        row = scheduler.get(session, "weekly_review")
        row.next_run_at = _days_ago(0.01)

    assert scheduler.tick() >= 1
    run_pipeline(providers)

    with user_session(user_id) as session:
        (insight,) = session.scalars(select(Insight).where(Insight.kind == review.WEEKLY))
        paragraphs = body.from_json(insight.body)
        assert {p.section for p in paragraphs} == {
            review.CAME_UP,
            review.CHANGED,
            review.CONSIDER,
        }
        assert all(p.cited for p in paragraphs)
        graph = load_graph(session)
        assert body.live(session, graph, body.all_cited(paragraphs)) == set(
            body.all_cited(paragraphs)
        )
        assert insight.period_from is not None and insight.period_to is not None
        assert insight.period_to - insight.period_from == datetime.timedelta(days=7)
        run = session.get(Run, insight.run_id)
        assert run is not None and (run.kind, run.status) == ("insight.weekly_review", "succeeded")
        schedule = session.scalars(
            select(Schedule).where(Schedule.job_kind == "weekly_review")
        ).one()
        assert schedule.last_run_at is not None and schedule.next_run_at > _now()
    # Built in code from the atlas: no model was asked.
    assert isinstance(providers.extraction, FakeExtractionModel)
    assert providers.extraction.calls == []


# --- What it holds ----------------------------------------------------------------


def test_what_came_up_is_the_owners_words_from_the_period(db: Session, user_id: uuid.UUID) -> None:
    builder = _atlas(db, user_id)

    came = _section(_build(db), review.CAME_UP)

    assert [p.text for p in came] == ["“dread” came up twice.", "“tiredness” came up once."]
    assert came[0].cited[0] == body.Ref(NODE, builder.nodes["dread"].id)
    said = {s.id: s.text for s in db.scalars(select(Statement))}
    # The older entry is outside the week.
    assert [said[ref.id] for ref in came[0].cited[1:]] == [
        "Dread again on Sunday night.",
        "The dread was back before the planning meeting.",
    ]


def test_what_changed_is_what_is_new_and_a_guess_says_so(db: Session, user_id: uuid.UUID) -> None:
    builder = _atlas(db, user_id)
    found = _tension(
        db, user_id, builder.nodes["dread"], "wanting rest and fearing it", _days_ago(2)
    )
    _tension(db, user_id, builder.nodes["dread"], "an older invented tension", _days_ago(40))

    changed = _section(_build(db), review.CHANGED)

    # "dread" was first said three weeks ago, so it is not new this week.
    assert [(p.text, p.label) for p in changed] == [
        ("“tiredness” came up for the first time.", None),
        ("A possible tension, a guess: wanting rest and fearing it.", "hypothesis"),
    ]
    assert changed[0].cited == (body.Ref(NODE, builder.nodes["tiredness"].id),)
    assert changed[1].cited == (body.Ref(DERIVED, found.id),)


def test_the_month_looks_further_back_than_the_week(db: Session, user_id: uuid.UUID) -> None:
    _atlas(db, user_id)

    came = _section(_build(db, review.MONTHLY), review.CAME_UP)
    changed = _section(_build(db, review.MONTHLY), review.CHANGED)

    assert came[0].text == "“dread” came up 3 times."
    assert {p.text for p in changed} == {
        "“dread” came up for the first time.",
        "“tiredness” came up for the first time.",
    }


def _practice(session: Session, user_id: uuid.UUID, title: str, **fields: object) -> Practice:
    row = Practice(user_id=user_id, kind="breathwork", title=title, origin="link", **fields)
    session.add(row)
    session.flush()
    return row


def test_what_was_practised_is_named_once_and_never_counted(
    db: Session, user_id: uuid.UUID
) -> None:
    """Rule 17: nothing measures attendance. Three times or one, the line is the same."""
    builder = _atlas(db, user_id)
    tool = builder.source("An invented session", _days_ago(30)).node(
        "behaviour", "slow breathing", "coping_tool"
    )
    linked = _practice(db, user_id, "Slow breathing", coping_tool_id=tool.id)
    note = _entry(builder, _days_ago(2), "A note", kind="note")
    said = note.say("self", "My shoulders dropped by the end.")
    noted = _practice(db, user_id, "A body scan")
    bare = _practice(db, user_id, "A walk")
    for days in (1, 2, 4):
        db.add(
            PracticeSession(
                user_id=user_id,
                practice_id=linked.id,
                started_at=_days_ago(days),
                ended_at=_days_ago(days),
            )
        )
    db.add_all(
        [
            PracticeSession(
                user_id=user_id,
                practice_id=noted.id,
                started_at=_days_ago(2),
                ended_at=_days_ago(2),
                note_source_id=note.source.id,
            ),
            # Started and left: not something the owner did.
            PracticeSession(
                user_id=user_id,
                practice_id=_practice(db, user_id, "Left halfway", coping_tool_id=tool.id).id,
                started_at=_days_ago(1),
                ended_at=None,
            ),
            # Nothing in the atlas stands behind this one, so it is not written.
            PracticeSession(
                user_id=user_id,
                practice_id=bare.id,
                started_at=_days_ago(1),
                ended_at=_days_ago(1),
            ),
            # Outside the week.
            PracticeSession(
                user_id=user_id,
                practice_id=_practice(db, user_id, "An older one", coping_tool_id=tool.id).id,
                started_at=_days_ago(20),
                ended_at=_days_ago(20),
            ),
        ]
    )
    db.flush()

    done = _section(_build(db), review.PRACTISED)

    assert sorted((p.text, p.cited) for p in done) == sorted(
        [
            ("You did “Slow breathing”.", (body.Ref(NODE, tool.id),)),
            ("You did “A body scan”.", (body.Ref(STATEMENT, said.id),)),
        ]
    )
    everything = " ".join(p.text for p in _build(db) if p.section == review.PRACTISED)
    assert not any(word in everything for word in ("times", "twice", "3", "streak", "days"))


def test_an_experiment_closed_in_the_period_is_named_with_what_was_said(
    db: Session, user_id: uuid.UUID
) -> None:
    builder = _atlas(db, user_id)
    note = _entry(builder, _days_ago(1), "How it went", kind="note")
    said = note.say("self", "The mornings felt easier.")
    today = _now().date()
    db.add(
        Experiment(
            user_id=user_id,
            title="No phone before nine",
            starts_on=today - datetime.timedelta(days=14),
            ends_on=today,
            state="closed",
            outcome_source_id=note.source.id,
            closed_at=_days_ago(1),
        )
    )
    db.flush()

    done = _section(_build(db), review.PRACTISED)

    assert [(p.text, p.cited) for p in done] == [
        (
            "You closed the experiment “No phone before nine” and said how it went.",
            (body.Ref(STATEMENT, said.id),),
        )
    ]


def test_one_thing_to_consider_and_only_one(db: Session, user_id: uuid.UUID) -> None:
    builder = _atlas(db, user_id)

    (plain,) = _section(_build(db), review.CONSIDER)
    assert plain.text == "One thing to consider: what “dread” has been about lately."
    assert plain.cited[0] == body.Ref(NODE, builder.nodes["dread"].id)

    _tension(db, user_id, builder.nodes["dread"], "an older invented tension", _days_ago(40))
    latest = _tension(
        db, user_id, builder.nodes["dread"], "wanting rest and fearing it", _days_ago(2)
    )
    (guess,) = _section(_build(db), review.CONSIDER)
    assert guess.text == (
        "One thing to consider, a possible tension, a guess: wanting rest and fearing it."
    )
    assert (guess.label, guess.cited) == ("hypothesis", (body.Ref(DERIVED, latest.id),))


def test_a_period_with_nothing_in_it_has_no_review(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    builder = Builder(db, user_id)
    old = _entry(builder, _days_ago(60), "An older invented entry")
    old.link(old.say("self", "I felt dread."), old.node("feeling", "dread"))
    old.commit()
    _tension(db, user_id, builder.nodes["dread"], "an older invented tension", _days_ago(50))

    assert _build(db) == []
    run = _run(db, user_id, providers, review.WEEKLY)

    assert run is not None and run.status == "succeeded"
    assert db.scalars(select(Insight)).all() == []


# --- Keeping and replacing --------------------------------------------------------


def test_a_review_built_again_the_same_day_replaces_that_days_and_keeps_earlier_ones(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    _atlas(db, user_id)
    first = _run(db, user_id, providers, review.WEEKLY)
    assert first is not None
    (made,) = db.scalars(select(Insight))
    # Last week's review, as if built seven days ago.
    assert made.period_from is not None and made.period_to is not None
    made.period_from = made.period_from - datetime.timedelta(days=7)
    made.period_to = made.period_to - datetime.timedelta(days=7)
    db.flush()

    second = _run(db, user_id, providers, review.WEEKLY)
    third = _run(db, user_id, providers, review.WEEKLY)
    _run(db, user_id, providers, review.MONTHLY)

    assert second is not None and third is not None
    db.expire_all()
    weekly = list(db.scalars(select(Insight).where(Insight.kind == review.WEEKLY)))
    assert sorted(i.run_id for i in weekly) == sorted([first.id, third.id])
    assert len(db.scalars(select(Insight).where(Insight.kind == review.MONTHLY)).all()) == 1


def test_a_paragraph_resting_on_a_deleted_item_is_hidden_at_once(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    """Rule 19, before any job has run again."""
    builder = _atlas(db, user_id)
    _run(db, user_id, providers, review.WEEKLY)
    (insight,) = db.scalars(select(Insight))
    before, held = body.visible(db, load_graph(db), insight)
    assert held == 0 and any("tiredness" in p.text for p in before)

    soft_delete(db, Node, {builder.nodes["tiredness"].id})

    after, held = body.visible(db, load_graph(db), insight)
    assert held == 2  # where it came up, and where it was new
    assert not any("tiredness" in p.text for p in after)
    assert any("dread" in p.text for p in after)


def test_asking_for_a_review_twice_queues_one(db: Session, user_id: uuid.UUID) -> None:
    assert runner.enqueue_review(db, user_id, review.WEEKLY) is True
    assert runner.enqueue_review(db, user_id, review.WEEKLY) is False
    assert runner.enqueue_review(db, user_id, review.MONTHLY) is True
    assert runner.review_pending(db) is True


# --- The pages' routes, home and therapy (M28-T3, T4) ------------------------------


def _review_for(
    account_id: uuid.UUID, providers: Providers, kind: str = review.WEEKLY
) -> uuid.UUID:
    with user_session(account_id) as session:
        _atlas(session, account_id)
        _run(session, account_id, providers, kind)
        return session.scalars(select(Insight.id).where(Insight.kind == kind)).one()


def test_the_owner_reads_their_reviews_newest_first_with_what_each_line_rests_on(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    assert signed_in.get(f"{API}/reviews").json() == {"reviews": [], "building": False}
    review_id = _review_for(account[0], providers)

    listed = signed_in.get(f"{API}/reviews").json()

    (only,) = listed["reviews"]
    assert (only["id"], only["kind"], only["model"]) == (str(review_id), "weekly_review", None)
    assert all(p["cited"] for p in only["paragraphs"])
    first = only["paragraphs"][0]
    assert (first["section"], first["text"]) == ("came_up", "“dread” came up twice.")
    assert [c["kind"] for c in first["cited"]] == ["node", "statement", "statement"]
    assert signed_in.get(f"{API}/insights/{review_id}").json()["id"] == str(review_id)


def test_the_owner_asks_for_a_review_and_the_worker_builds_it(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    with user_session(account[0]) as session:
        _atlas(session, account[0])

    asked = signed_in.post(f"{API}/reviews", json={"kind": "monthly_review"})
    again = signed_in.post(f"{API}/reviews", json={"kind": "monthly_review"})

    assert (asked.status_code, again.status_code) == (202, 202)
    assert asked.json()["building"] is True
    run_pipeline(providers)
    listed = signed_in.get(f"{API}/reviews").json()
    assert listed["building"] is False
    assert [r["kind"] for r in listed["reviews"]] == ["monthly_review"]
    assert signed_in.post(f"{API}/reviews", json={"kind": "digest"}).status_code == 422


def test_a_new_review_is_on_home_until_the_owner_opens_their_reviews(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    def surfaced() -> list[dict[str, object]]:
        return [c for c in signed_in.get(f"{API}/home").json()["cards"] if c["kind"] == "surfaced"]

    assert surfaced() == []
    review_id = _review_for(account[0], providers)

    assert surfaced() == [
        {
            "kind": "surfaced",
            "title": "Your week in review",
            "detail": None,
            "at": None,
            "href": f"/reviews/{review_id}",
        }
    ]
    # A review with nothing left to show is not offered.
    with user_session(account[0]) as session:
        ids = set(session.scalars(select(Node.id)))
        soft_delete(session, Node, ids)
    assert surfaced() == []
    with user_session(account[0]) as session:
        session.execute(
            update(Node).where(Node.id.in_(ids)).values(deleted_at=None, deleted_reason=None)
        )
    assert len(surfaced()) == 1
    # Seen only up to an earlier moment: the review made after it is still offered.
    earlier = (_now() - datetime.timedelta(days=1)).isoformat()
    assert signed_in.post(f"{API}/reviews/seen", json={"until": earlier}).status_code == 204
    assert len(surfaced()) == 1
    written = signed_in.get(f"{API}/reviews").json()["reviews"][0]["written_at"]
    assert signed_in.post(f"{API}/reviews/seen", json={"until": written}).status_code == 204
    assert surfaced() == []
    # The mark never moves back.
    signed_in.post(f"{API}/reviews/seen", json={"until": earlier})
    assert surfaced() == []
    assert signed_in.post(f"{API}/reviews/seen").status_code == 422
    # Opening home made the owner's schedules.
    assert len(signed_in.get(f"{API}/schedules").json()["schedules"]) == 3


def test_a_line_of_a_review_becomes_a_note_for_therapy(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    """M28-T4: the flagged line is in "To bring up" and in the brief before a session."""
    review_id = _review_for(account[0], providers)

    put = signed_in.put(
        f"{API}/therapy/flags",
        json={"target_kind": "insight", "target_id": str(review_id), "part": 0, "note": "Ask why"},
    )

    assert put.status_code in (200, 201), put.json()
    (flag,) = signed_in.get(f"{API}/therapy/flags").json()["flags"]
    assert (flag["text"], flag["insight_kind"], flag["note"]) == (
        "“dread” came up twice.",
        "weekly_review",
        "Ask why",
    )
    with user_session(account[0]) as session:
        lines = brief.flagged(session, load_graph(session))
    assert next(p.text for p in lines).startswith(
        "To bring up, from a weekly review: “dread” came up twice."
    )


def test_reviews_need_a_signed_in_owner_and_are_the_owners_alone(
    client: TestClient, user_id: uuid.UUID, other_user_id: uuid.UUID, providers: Providers
) -> None:
    assert client.get(f"{API}/reviews").status_code == 401
    until = {"until": _now().isoformat()}
    assert client.post(f"{API}/reviews/seen", json=until).status_code in (401, 403)
    _review_for(user_id, providers)
    with user_session(other_user_id) as session:
        assert session.scalars(select(Insight)).all() == []
