"""Tensions (M17-T4). Invented data only."""

import datetime
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from atlas.analysis import derived, runner
from atlas.db.live import with_derived
from atlas.db.models import Edge, Evidence, Node, Run, Statement
from atlas.graph.store import load_graph
from atlas.providers.base import Providers
from atlas.settings import get_settings
from tests.support import Builder

UTC = datetime.UTC


def build(db: Session, user_id: uuid.UUID) -> Builder:
    builder = Builder(db, user_id)
    s = builder.source("Invented session", datetime.datetime(2026, 1, 5, 9, tzinfo=UTC))
    rest = s.node("need", "rest")
    promotion = s.node("goal", "the promotion")
    care = s.node("value", "being there for people")
    strong = s.node("belief", "I am good at my job")
    walking = s.node("behaviour", "walking")
    calm = s.node("feeling", "calm")
    for node in (rest, promotion, care, walking, calm):
        s.link(s.say("self", f"Invented line about {node.name}."), node)
    # The owner states one conflict; the therapist names another.
    s.link(
        s.say("self", "Invented: rest and the promotion pull apart."),
        s.edge("CONFLICTS_WITH", "rest", "the promotion"),
    )
    s.link(
        s.say("therapist", "Invented: caring for others seems to cost you rest."),
        s.edge("CONFLICTS_WITH", "being there for people", "rest"),
    )
    # A belief the owner has spoken for and against.
    s.link(s.say("self", "Invented: I am good at my job."), strong)
    s.link(s.say("self", "Invented: I am no good at my job."), strong, stance="contradicts")
    # A link said both ways.
    helps = s.edge("HELPS", "walking", "calm")
    s.link(s.say("self", "Invented: walking calms me."), helps)
    s.link(s.say("self", "Invented: walking did nothing for me."), helps, stance="contradicts")
    s.commit()
    db.flush()
    return builder


def analyse(db: Session, user_id: uuid.UUID, providers: Providers) -> Run:
    run = runner.run(db, user_id, "tensions", providers, get_settings())
    db.expire_all()
    return run


def stored(db: Session) -> dict[str, derived.Item]:
    return {item.name: item for item in derived.load(db, load_graph(db), "tension")}


def sides(db: Session, item: derived.Item) -> set[str]:
    by_id = dict(db.execute(select(Node.id, Node.name)).all())
    return {by_id[i] for i in item.cited("BETWEEN")}


def test_tensions_come_from_conflicts_and_from_evidence_both_ways(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    build(db, user_id)
    run = analyse(db, user_id, providers)
    found = stored(db)
    assert set(found) == {
        "rest and the promotion",
        "being there for people and rest",
        "I am good at my job, both ways",
        "calm and walking",
    }
    assert sides(db, found["rest and the promotion"]) == {"rest", "the promotion"}
    assert sides(db, found["I am good at my job, both ways"]) == {"I am good at my job"}
    # Never stated: the therapist's naming makes an observation, everything else a hypothesis.
    assert {name: item.status for name, item in found.items()} == {
        "rest and the promotion": "hypothesis",
        "being there for people and rest": "observed",
        "I am good at my job, both ways": "hypothesis",
        "calm and walking": "hypothesis",
    }
    assert all(item.run_id == run.id for item in found.values())
    assert run.usage == {
        "tensions": 4, "kept": 0, "new": 4, "removed": 0,
        "conflict": 2, "contested_concept": 1, "contested_link": 1,
    }  # fmt: skip


def test_running_it_again_leaves_identical_rows_and_ids(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    build(db, user_id)
    analyse(db, user_id, providers)
    before = {name: item.id for name, item in stored(db).items()}

    def counts() -> list[int | None]:
        return [
            db.scalar(with_derived(select(func.count()).select_from(model)))
            for model in (Node, Edge, Run)
        ]

    rows = counts()
    run = analyse(db, user_id, providers)
    assert counts() == rows
    assert {name: item.id for name, item in stored(db).items()} == before
    assert run.usage is not None and (run.usage["kept"], run.usage["new"]) == (4, 0)


def test_a_deleted_contradiction_ends_the_tension(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    build(db, user_id)
    analyse(db, user_id, providers)
    against = db.scalars(
        select(Statement.id).where(Statement.text.like("%no good at my job%"))
    ).one()
    now = datetime.datetime.now(UTC)
    db.execute(update(Statement).where(Statement.id == against).values(deleted_at=now))
    db.execute(update(Evidence).where(Evidence.statement_id == against).values(deleted_at=now))
    db.expire_all()
    run = analyse(db, user_id, providers)
    assert "I am good at my job, both ways" not in stored(db)
    assert run.usage is not None and run.usage["removed"] == 1


def test_a_deleted_side_takes_the_tension_out_of_every_read_at_once(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    builder = build(db, user_id)
    analyse(db, user_id, providers)
    db.execute(
        update(Node)
        .where(Node.id == builder.nodes["rest"].id)
        .values(deleted_at=datetime.datetime.now(UTC))
    )
    db.expire_all()
    assert set(stored(db)) == {"I am good at my job, both ways", "calm and walking"}
    analyse(db, user_id, providers)
    assert set(stored(db)) == {"I am good at my job, both ways", "calm and walking"}


def test_the_owner_is_never_a_side(db: Session, user_id: uuid.UUID, providers: Providers) -> None:
    builder = Builder(db, user_id)
    s = builder.source("Invented session", datetime.datetime(2026, 1, 5, 9, tzinfo=UTC))
    me = db.scalars(select(Node).where(Node.attributes["is_self"].as_boolean().is_(True))).one()
    builder.nodes["Me"] = me
    lazy = s.node("belief", "I am lazy")
    s.link(s.say("self", "Invented: I am lazy."), lazy)
    about = s.edge("ABOUT", "I am lazy", "Me")
    s.link(s.say("self", "Invented: that is about me."), about)
    s.link(s.say("self", "Invented: no, that is not about me."), about, stance="contradicts")
    s.commit()
    db.flush()
    analyse(db, user_id, providers)
    (tension,) = stored(db).values()
    assert sides(db, tension) == {"I am lazy"} and tension.name == "I am lazy, both ways"
