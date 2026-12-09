"""Patterns (M17-T3). Invented data only."""

import datetime
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from atlas.analysis import derived, patterns, runner
from atlas.analysis.patterns import EventSteps
from atlas.db.live import with_derived
from atlas.db.models import Edge, Node, Run
from atlas.graph.store import load_graph
from atlas.providers.base import Providers
from atlas.settings import get_settings
from tests.support import Builder, SourceBuilder

UTC = datetime.UTC
TYPES = {
    "dread": "feeling", "going quiet": "behaviour", "relief": "feeling", "shame": "feeling",
    "tight chest": "sensation",
}  # fmt: skip


def occasion(
    s: SourceBuilder,
    event: str,
    steps: list[str],
    *,
    led_to: list[tuple[str, str]] = (),  # type: ignore[assignment]
) -> None:
    """One invented event and what showed up in it, in order."""
    s.link(s.say("self", f"Invented line about {event}."), s.node("event", event))
    for place, name in enumerate(steps, 1):
        s.link(s.say("self", f"Invented line about {name} at {event}."), s.node(TYPES[name], name))
        edge = s.edge("OCCURRED_IN", name, event)
        edge.attributes = {"order": place}
        s.link(s.say("self", f"Invented line placing {name} in {event}."), edge)
    for first, second in led_to:
        for name in (first, second):
            s.link(
                s.say("self", f"Invented line about {name} at {event}."), s.node(TYPES[name], name)
            )
        edge = s.edge("LED_TO", first, second)
        edge.context_event_id = s.builder.nodes[event].id
        s.link(s.say("self", f"Invented line: {first} led to {second}."), edge)


def two_sessions(db: Session, user_id: uuid.UUID) -> Builder:
    builder = Builder(db, user_id)
    one = builder.source("Invented session one", datetime.datetime(2026, 1, 5, 9, tzinfo=UTC))
    occasion(one, "the January review", ["dread", "going quiet", "relief"])
    occasion(one, "the team lunch", ["shame", "relief"])
    one.commit()
    two = builder.source("Invented session two", datetime.datetime(2026, 2, 9, 9, tzinfo=UTC))
    occasion(two, "the February review", ["dread", "tight chest", "going quiet", "relief"])
    two.commit()
    db.flush()
    return builder


def analyse(db: Session, user_id: uuid.UUID, providers: Providers) -> Run:
    run = runner.run(db, user_id, "patterns", providers, get_settings())
    db.expire_all()
    return run


def stored(db: Session) -> list[derived.Item]:
    return derived.load(db, load_graph(db), "pattern")


def names(db: Session, ids: list[uuid.UUID]) -> list[str]:
    by_id = dict(db.execute(select(Node.id, Node.name)).all())
    return [by_id[i] for i in ids]


def test_a_sequence_seen_in_events_from_two_sources_becomes_a_pattern(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    two_sessions(db, user_id)
    run = analyse(db, user_id, providers)
    (pattern,) = stored(db)
    assert names(db, pattern.cited("HAS_STEP")) == ["dread", "going quiet", "relief"]
    assert sorted(names(db, pattern.cited("SEEN_IN"))) == [
        "the February review", "the January review",
    ]  # fmt: skip
    assert pattern.name == "dread, then going quiet, then relief"
    # Something a job noticed: a hypothesis, under its run, and no part of the graph.
    assert (pattern.status, pattern.run_id) == ("hypothesis", run.id)
    assert run.usage == {"patterns": 1, "kept": 0, "new": 1, "removed": 0, "events": 3}
    graph = load_graph(db)
    assert graph.node(pattern.id) is None
    assert all(n.type != "pattern" for n in graph.nodes())


def test_a_sequence_told_in_one_source_only_is_no_pattern(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    builder = Builder(db, user_id)
    one = builder.source("Invented session", datetime.datetime(2026, 1, 5, 9, tzinfo=UTC))
    occasion(one, "the January review", ["dread", "going quiet"])
    occasion(one, "the February review", ["dread", "going quiet"])
    one.commit()
    analyse(db, user_id, providers)
    assert stored(db) == []


def test_running_it_again_leaves_identical_rows_and_the_same_id(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    two_sessions(db, user_id)
    analyse(db, user_id, providers)
    (before,) = stored(db)

    def counts() -> list[int | None]:
        return [
            db.scalar(with_derived(select(func.count()).select_from(model)))
            for model in (Node, Edge, Run)
        ]

    rows = counts()
    run = analyse(db, user_id, providers)
    (after,) = stored(db)
    assert counts() == rows
    assert after.id == before.id and after == before.__class__(
        **{**before.__dict__, "run_id": run.id}
    )
    assert run.usage is not None and (run.usage["kept"], run.usage["new"]) == (1, 0)


def test_a_pattern_seen_once_more_keeps_its_id_and_gains_the_event(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    builder = two_sessions(db, user_id)
    analyse(db, user_id, providers)
    (before,) = stored(db)
    three = builder.source("Invented session three", datetime.datetime(2026, 3, 9, 9, tzinfo=UTC))
    occasion(three, "the March review", ["dread", "going quiet", "relief"])
    three.commit()
    analyse(db, user_id, providers)
    (after,) = stored(db)
    assert after.id == before.id and len(after.cited("SEEN_IN")) == 3


def test_led_to_places_steps_in_an_event_that_carry_no_order(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    builder = Builder(db, user_id)
    one = builder.source("Invented session one", datetime.datetime(2026, 1, 5, 9, tzinfo=UTC))
    occasion(one, "the January review", [], led_to=[("dread", "going quiet")])
    one.commit()
    two = builder.source("Invented session two", datetime.datetime(2026, 2, 9, 9, tzinfo=UTC))
    occasion(two, "the February review", ["dread", "going quiet"])
    two.commit()
    analyse(db, user_id, providers)
    (pattern,) = stored(db)
    assert names(db, pattern.cited("HAS_STEP")) == ["dread", "going quiet"]


def test_a_deleted_step_takes_the_pattern_out_of_every_read_and_the_next_run(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    builder = two_sessions(db, user_id)
    analyse(db, user_id, providers)
    assert len(stored(db)) == 1
    db.execute(
        update(Node)
        .where(Node.id == builder.nodes["going quiet"].id)
        .values(deleted_at=datetime.datetime.now(UTC))
    )
    db.expire_all()
    # At once, before the job has run again: the pattern cites a concept that is gone.
    assert stored(db) == []
    # And the next run never sees the deleted concept: what is left is a shorter pattern.
    analyse(db, user_id, providers)
    (pattern,) = stored(db)
    assert names(db, pattern.cited("HAS_STEP")) == ["dread", "relief"]


def test_a_shorter_sequence_is_kept_only_when_it_is_seen_in_more_events() -> None:
    a, b, c, d = (uuid.UUID(int=i) for i in range(1, 5))
    s1, s2, s3 = (frozenset({uuid.UUID(int=i)}) for i in (11, 12, 13))
    e1, e2, e3 = (uuid.UUID(int=i) for i in (21, 22, 23))
    found = patterns.mine(
        [
            EventSteps(e1, (a, b, c), s1),
            EventSteps(e2, (a, d, b, c), s2),
            EventSteps(e3, (b, c), s3),
        ]
    )
    assert [(f.steps, f.events) for f in found] == [((a, b, c), (e1, e2)), ((b, c), (e1, e2, e3))]
    # The same steps in the other order are another sequence, and no pattern alone.
    assert patterns.mine([EventSteps(e1, (a, b), s1), EventSteps(e2, (b, a), s2)]) == []


def test_steps_are_ordered_by_stated_order_and_by_what_led_to_what() -> None:
    a, b, c, d = (uuid.UUID(int=i) for i in range(1, 5))
    assert patterns._ordered({a: 2, b: 1, c: None}, {(c, b)}) == (c, b, a)
    assert patterns._ordered({a: None, b: None, c: None, d: None}, {(d, a), (a, c)}) == (b, d, a, c)
    # Links that contradict each other do not lose a step.
    assert set(patterns._ordered({a: None, b: None}, {(a, b), (b, a)})) == {a, b}
    assert patterns.shared((a, b, c, d), (b, a, c, d)) in {(a, c, d), (b, c, d)}
