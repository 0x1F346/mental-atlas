"""The review written to one file, for the owner to hand over (D-199)."""

import fnmatch
import json
import stat
import uuid
from pathlib import Path

from atlas.db.session import user_session
from atlas.evaluation.fixtures import ingest, load_fixture
from atlas.evaluation.oracle import oracle_handlers
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeExtractionModel
from atlas.review import handover
from tests.conftest import run_pipeline


def test_the_file_holds_the_whole_review_and_only_its_owner_can_read_it(
    user_id: uuid.UUID, providers: Providers, tmp_path: Path
) -> None:
    fixture = load_fixture("session_one")
    model = providers.extraction
    assert isinstance(model, FakeExtractionModel)
    model.handlers = oracle_handlers([fixture])
    with user_session(user_id) as session:
        source_id = ingest(session, user_id, fixture)
    run_pipeline(providers)

    path = tmp_path / "review-file.json"
    with user_session(user_id) as session:
        found = handover.newest_source(session)
        assert found is not None and found.id == source_id
        counts = handover.write(handover.build(session, found), path)

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    document = json.loads(path.read_text(encoding="utf-8"))
    assert counts["segments"] == len(fixture.turns) == len(document["segments"])
    assert counts["runes"] == len(document["reading"]["proposal"]["nodes"]) > 0
    assert document["statements_reading"]["counts"]["statements"] == counts["statements"]
    assert counts["statements"] == len(document["statements"]) > 0
    assert {s["role"] for s in document["segments"]} >= {"self"}


def test_the_default_file_is_one_git_ignores() -> None:
    # Read from the ignore file itself: the tests also run in a copy with no repository.
    root = Path(__file__).resolve().parents[2]
    patterns = (root / ".gitignore").read_text(encoding="utf-8").split()
    assert any(fnmatch.fnmatch("review-file.json", pattern) for pattern in patterns)
