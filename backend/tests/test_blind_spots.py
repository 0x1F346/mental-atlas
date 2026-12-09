"""Blind spots (M17-T5). Invented data only."""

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
    one = builder.source("Invented session one", datetime.datetime(2026, 1, 5, 9, tzinfo=UTC))
    two = builder.source("Invented session two", datetime.datetime(2026, 2, 9, 9, tzinfo=UTC))
    for s in (one, two):
        # Only the therapist names it, in both sittings.
        s.link(
            s.say("therapist", "Invented: you seem to put yourself last."),
            s.node("behaviour", "putting myself last"),
        )
        # Nobody names it; it is read between the lines, in both sittings.
        s.link(
            s.say("self", "Invented line with envy under it."),
            s.node("feeling", "envy"),
            basis="implied",
        )
        # The owner says it themselves: not a blind spot.
        s.link(s.say("self", "Invented: I felt dread."), s.node("feeling", "dread"))
        # The therapist names it and the owner says no: looked at, not unseen.
        s.link(s.say("therapist", "Invented: is that anger?"), s.node("feeling", "anger"))
    two.link(
        two.say("self", "Invented: no, I am not angry."),
        builder.nodes["anger"],
        stance="contradicts",
    )
    # Observed once only: one source is not enough.
    one.link(one.say("therapist", "Invented: there is grief here."), one.node("feeling", "grief"))
    one.commit()
    two.commit()
    db.flush()
    return builder


def analyse(db: Session, user_id: uuid.UUID, providers: Providers) -> Run:
    run = runner.run(db, user_id, "blind_spots", providers, get_settings())
    db.expire_all()
    return run


def stored(db: Session) -> dict[str, derived.Item]:
    return {item.name: item for item in derived.load(db, load_graph(db), "blind_spot")}


def test_a_blind_spot_is_unnamed_by_the_owner_and_seen_in_two_sources(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    builder = build(db, user_id)
    run = analyse(db, user_id, providers)
    found = stored(db)
    assert set(found) == {"putting myself last", "envy"}
    # It carries its concept's status and cites the concept.
    assert found["putting myself last"].status == "observed"
    assert found["envy"].status == "hypothesis"
    assert found["envy"].cited("CONCERNS") == [builder.nodes["envy"].id]
    assert all(item.run_id == run.id for item in found.values())
    assert run.usage == {
        "blind_spots": 2, "kept": 0, "new": 2, "removed": 0, "observed": 1, "hypothesis": 1,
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
    analyse(db, user_id, providers)
    assert counts() == rows
    assert {name: item.id for name, item in stored(db).items()} == before


def test_once_the_owner_names_it_the_blind_spot_is_gone(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    builder = build(db, user_id)
    analyse(db, user_id, providers)
    three = builder.source("Invented session three", datetime.datetime(2026, 3, 9, 9, tzinfo=UTC))
    three.link(
        three.say("self", "Invented: I do put myself last."),
        three.node("behaviour", "putting myself last"),
    )
    three.commit()
    db.flush()
    run = analyse(db, user_id, providers)
    assert set(stored(db)) == {"envy"}
    assert run.usage is not None and run.usage["removed"] == 1


def test_deleted_evidence_and_deleted_concepts_never_reach_the_job(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    builder = build(db, user_id)
    analyse(db, user_id, providers)
    now = datetime.datetime.now(UTC)
    # The owner deletes the concept behind one blind spot: gone from every read at once.
    db.execute(update(Node).where(Node.id == builder.nodes["envy"].id).values(deleted_at=now))
    db.expire_all()
    assert set(stored(db)) == {"putting myself last"}
    # And one of the two statements behind the other: it is now in one source only.
    said = db.scalars(
        select(Statement.id)
        .where(Statement.text.like("%put yourself last%"))
        .order_by(Statement.id)
    ).first()
    db.execute(update(Statement).where(Statement.id == said).values(deleted_at=now))
    db.execute(update(Evidence).where(Evidence.statement_id == said).values(deleted_at=now))
    db.expire_all()
    analyse(db, user_id, providers)
    assert stored(db) == {}
