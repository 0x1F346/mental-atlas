"""A scorecard runs only in a scratch database (review 2026-12, F-27)."""

import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import SecretStr

from atlas.evaluation.companion import run_companion_eval
from atlas.evaluation.fixtures import fixture_names
from atlas.evaluation.runner import EvalRefused, require_scratch, run_eval
from atlas.providers.base import Providers
from atlas.settings import REPO_ROOT, get_settings

# Nothing listens here: reaching it would fail in another way than a refusal.
NOWHERE = "postgresql+psycopg://nobody:nothing@127.0.0.1:1"


def named(database: str) -> dict[str, SecretStr]:
    address = SecretStr(f"{NOWHERE}/{database}")
    return {"database_url": address, "database_owner_url": address}


@pytest.mark.parametrize("database", ["atlas", "atlas_e2e", "postgres"])
def test_a_scorecard_is_refused_outside_a_scratch_database(
    database: str, providers: Providers
) -> None:
    settings = get_settings().model_copy(update=named(database))
    with pytest.raises(EvalRefused):
        run_eval(settings, fixture_names(), live=False, history=None)
    with pytest.raises(EvalRefused):
        run_companion_eval(settings, providers, "session_one", [])


def test_one_address_that_is_not_scratch_is_enough_to_refuse() -> None:
    settings = get_settings().model_copy(
        update={"database_owner_url": SecretStr(f"{NOWHERE}/atlas")}
    )
    with pytest.raises(EvalRefused):
        require_scratch(settings)
    require_scratch(get_settings())  # The test database is a scratch one.


@pytest.mark.parametrize("script", ["run_eval.py", "run_safety.py", "run_companion.py"])
def test_an_entry_point_started_with_no_word_about_providers_does_not_go_live(
    script: str,
) -> None:
    path = Path(REPO_ROOT) / "evals" / script
    started = subprocess.run(
        [sys.executable, str(path)], capture_output=True, text=True, timeout=60, check=False
    )
    assert started.returncode == 2
    assert "--providers" in started.stderr
