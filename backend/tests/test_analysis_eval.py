"""The analysis scorecard and the test-data fields its fixtures use (M17-T6). Invented data only."""

import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.analysis import patterns
from atlas.db.models import Edge, Evidence, Node
from atlas.db.session import user_session
from atlas.evaluation.analysis import (
    AnalysisOutcome,
    Count,
    fake_providers,
    load_fixtures,
    run_analysis_eval,
)
from atlas.evaluation.runner import EVAL_EMAIL_SUFFIX
from atlas.pipeline.test_data import BlobError, parse_test_data
from atlas.providers.base import Providers
from atlas.settings import get_settings
from tests.conftest import run_pipeline
from tests.test_test_data import upload

BLOB: dict[str, Any] = {
    "event": [{"name": "The talk, May", "life_area": "work"}],
    "feeling": [{"name": "nerves", "life_area": "work", "contradicted": 2}, "pride"],
    "behaviour": ["over-preparing"],
    "relationships": [
        {"type": "OCCURRED_IN", "from": "nerves", "to": "The talk, May", "order": 1},
        {"type": "OCCURRED_IN", "from": "pride", "to": "The talk, May", "order": 2},
        {"type": "LED_TO", "from": "nerves", "to": "over-preparing", "in_event": "The talk, May",
         "contradicted": 1},
    ],
}  # fmt: skip


def test_the_fake_run_meets_every_target_and_keeps_no_history(
    tmp_path: Path, owner_engine: Any
) -> None:
    history = tmp_path / "history.jsonl"
    fixtures = load_fixtures()
    assert len(fixtures) >= 2
    # Between them the fixtures expect something of every kind, and one expects no pattern.
    assert all(any(f.expected[kind] for f in fixtures) for kind in fixtures[0].expected)
    assert any(not f.expected["patterns"] for f in fixtures)
    outcome = run_analysis_eval(
        get_settings(), fake_providers(), fixtures, live=False, history=history
    )
    assert outcome.all_met, outcome.scorecard()
    assert not outcome.failed and not outcome.notes
    assert (outcome.unevidenced, outcome.rows_changed) == (0, 0)
    assert outcome.themes_before > 0 and outcome.themes_kept == outcome.themes_before
    assert not history.exists()
    with owner_engine.connect() as connection:
        left = connection.exec_driver_sql(
            f"SELECT count(*) FROM users WHERE email LIKE '%%{EVAL_EMAIL_SUFFIX}'"
        ).scalar_one()
    assert left == 0


def test_a_miss_an_extra_or_an_item_without_evidence_fails_the_scorecard() -> None:
    def outcome(**changes: Any) -> AnalysisOutcome:
        made = AnalysisOutcome(themes_before=2, themes_kept=2)
        for count in made.counts.values():
            count.add({"a", "b"}, {"a", "b"})
        for name, value in changes.items():
            setattr(made, name, value)
        return made

    assert outcome().all_met
    assert not outcome(unevidenced=1).all_met
    assert not outcome(rows_changed=1).all_met
    assert not outcome(themes_kept=1).all_met
    assert not outcome(failed=["invented"]).all_met
    missed = outcome()
    missed.counts["patterns"] = Count(expected=2, found=1, right=1)
    assert not missed.all_met and "NO" in missed.scorecard()
    extra = outcome()
    extra.counts["patterns"] = Count(expected=2, found=4, right=2)
    assert not extra.all_met
    # A fixture that expects no pattern and finds none measures nothing, and fails nothing.
    assert Count().recall is None and Count().precision is None


def test_test_data_carries_order_the_event_and_what_was_said_against(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    upload(signed_in, BLOB)
    run_pipeline(providers)
    with user_session(account[0]) as session:
        ids = dict(session.execute(select(Node.name, Node.id)).all())
        edges = {(e.type, e.from_node_id): e for e in session.scalars(select(Edge)).all()}
        first = edges[("OCCURRED_IN", ids["nerves"])]
        assert first.attributes == {"order": 1}
        led_to = edges[("LED_TO", ids["nerves"])]
        assert led_to.context_event_id == ids["The talk, May"]

        def stances(target_id: uuid.UUID) -> list[str]:
            rows = session.scalars(select(Evidence.stance).where(Evidence.target_id == target_id))
            return sorted(rows)

        assert stances(ids["nerves"]) == ["contradicts", "contradicts", "supports"]
        assert stances(led_to.id) == ["contradicts", "supports"]
        # Saying against it names nothing: the feeling is still the owner's own statement.
        nerves = session.get(Node, ids["nerves"])
        assert nerves is not None and nerves.status == "stated"
        # The steps of the event read back in the order given.
        from atlas.graph.store import load_graph

        (event,) = patterns.event_steps(load_graph(session, with_evidence=True))
        assert [n for n, i in ids.items() if i in event.steps[:1]] == ["nerves"]
        assert set(event.steps) == {ids["nerves"], ids["pride"], ids["over-preparing"]}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"type": "LED_TO", "from": "nerves", "to": "pride", "order": 1}, "order is only for"),
        ({"type": "OCCURRED_IN", "from": "nerves", "to": "The talk, May", "in_event": "The talk, May"},
         "in_event is not recorded"),
        ({"type": "LED_TO", "from": "nerves", "to": "pride", "in_event": "pride"},
         "names an event that is not in the blob"),
    ],
)  # fmt: skip
def test_order_and_event_are_refused_where_the_vocabulary_has_none(
    change: dict[str, Any], message: str
) -> None:
    with pytest.raises(BlobError, match=message):
        parse_test_data({**BLOB, "relationships": [change]})


def test_every_fixture_is_valid_test_data_and_names_only_what_it_holds() -> None:
    for path in sorted((Path(__file__).resolve().parents[2] / "evals/analysis").glob("*.json")):
        raw = json.loads(path.read_text())
        names: set[str] = set()
        for source in [*raw["sources"], raw["added"]]:
            parse_test_data(source["data"])
            for key, items in source["data"].items():
                if key != "relationships":
                    names |= {item if isinstance(item, str) else item["name"] for item in items}
        expected = raw["expected"]
        cited = {name for members in expected["themes"] for name in members}
        cited |= {n for p in expected["patterns"] for n in [*p["steps"], *p["events"]]}
        cited |= {name for sides in expected["tensions"] for name in sides}
        cited |= set(expected["blind_spots"])
        assert cited <= names, (path.name, cited - names)
