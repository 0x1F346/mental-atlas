import json
from pathlib import Path

from sqlalchemy import Engine, text

from atlas.domain.generated.vocabulary import VOCABULARY_VERSION
from atlas.evaluation.fixtures import fixture_names
from atlas.evaluation.runner import run_eval
from atlas.settings import get_settings


def test_oracle_run_meets_every_target_and_cleans_up(tmp_path: Path, owner_engine: Engine) -> None:
    history = tmp_path / "history.jsonl"
    outcome = run_eval(get_settings(), fixture_names(), live=False, history=history)

    assert outcome.all_met and not outcome.failed, outcome.scorecard
    assert outcome.results["statement_recall"] == 1.0
    assert outcome.results["diagnosis_rule_violations"] == 0
    assert set(outcome.per_fixture) == set(fixture_names())
    # Nothing was missed, so each fixture has only its line of counts, and no judge was paid.
    assert len(outcome.notes) == len(fixture_names()) and outcome.judge_cost_usd == 0
    assert all(" runes, " in note and "grouping made" in note for note in outcome.notes)
    assert outcome.stored == []
    line = json.loads(history.read_text().splitlines()[-1])
    assert line["providers"] == "oracle" and line["all_met"] is True
    assert line["prompt_versions"] == [
        "concepts_v13+group_v6", "statements_chat_v1", "statements_v4",
    ]  # fmt: skip
    # The conversation fixture went the way a real one does, and nothing of Ljós's
    # stuck: no statement from an owner turn that only agrees, no concept from his words.
    assert "chat_one" in outcome.per_fixture
    assert outcome.results["agreement_statements"] == 0
    assert outcome.results["ljos_concepts"] == 0
    assert line["schema_version"] == VOCABULARY_VERSION
    with owner_engine.connect() as connection:
        left = connection.execute(
            text("SELECT count(*) FROM users WHERE email LIKE '%@eval.invalid'")
        )
        assert left.scalar_one() == 0


def test_names_are_listed_only_when_asked_for(tmp_path: Path) -> None:
    """For the invented sessions, a run may say what was stored, by name (D-193)."""
    outcome = run_eval(get_settings(), ["session_three"], live=False, history=None, names=True)
    assert 'session_three: event/life_event (stated) "Mum\'s death" | turns ' in " ".join(
        line.rsplit("turns", 1)[0] + "turns " for line in outcome.stored
    )
    assert any(
        line.startswith('session_three: situation (stated) "whether to move')
        for line in outcome.stored
    )
    # What the reading gave back is listed too, with what the checks counted.
    assert any(line.startswith("session_three: the reading returned ") for line in outcome.stored)
    assert any(line.startswith("session_three: counted {") for line in outcome.stored)
    assert any("?" in line.rsplit("| turns", 1)[-1] for line in outcome.stored if "| turns" in line)


def test_a_statement_from_mere_agreement_fails_the_scorecard() -> None:
    from atlas.evaluation.scorecard import render

    good: dict[str, float | None] = {"agreement_statements": 0.0, "ljos_concepts": 0.0}
    base: dict[str, float | None] = dict.fromkeys(
        ("quote_validity", "speaker_attribution", "statement_recall", "concept_recall",
         "concept_precision", "type_accuracy", "status_accuracy", "life_area_agreement"),
        1.0,
    )  # fmt: skip
    base |= {"duplicate_rate": 0.0, "diagnosis_rule_violations": 0.0, "forbidden_concepts": 0.0,
             "run_together": 0.0, "self_connections": 0.0}  # fmt: skip
    assert render(base | good)[1] is True
    assert render(base | good | {"agreement_statements": 1.0})[1] is False
    assert render(base | good | {"ljos_concepts": 1.0})[1] is False
    # With no conversation among the fixtures the two measures are absent, not failed.
    card, met = render(base)
    assert met is True and "n/a" in card


def test_an_event_dated_by_another_is_not_a_second_telling_of_it() -> None:
    from atlas.evaluation.scorecard import _is

    want = {"match": ["selling the piano"], "not": ["a year after"]}
    fragments = ["selling the piano"]
    assert _is({"selling the piano at twenty"}, fragments, want)
    assert not _is({"moving north, a year after selling the piano"}, fragments, want)
    assert _is({"moving north, a year after selling the piano"}, fragments, {"match": fragments})
