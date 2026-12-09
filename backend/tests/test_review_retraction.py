"""Retraction stays exact across sources (review 2026-12). Invented text only."""

import datetime
import uuid

from sqlalchemy.orm import Session

from atlas.db import atlas_store
from tests.support import WORK, Builder, node_named
from tests.test_retraction import row_counts

UTC = datetime.UTC


def test_a_concept_kept_only_for_another_sources_relationship_goes_when_that_source_goes(
    db: Session, user_id: uuid.UUID
) -> None:
    baseline = row_counts(db)
    builder = Builder(db, user_id)
    first = builder.source("Invented one", datetime.datetime(2026, 1, 5, 9, tzinfo=UTC))
    first.link(first.say("self", "I felt dread before the review."), first.node("feeling", "dread"))
    first.commit()
    second = builder.source("Invented two", datetime.datetime(2026, 2, 9, 9, tzinfo=UTC))
    quiet = second.say("self", "The dread made me go quiet.")
    second.link(quiet, second.node("behaviour", "going quiet"), weights=WORK)
    # The second source supports the relationship, not the feeling itself.
    second.link(quiet, second.edge("LED_TO", "dread", "going quiet"), basis="implied")
    second.commit()

    atlas_store.retract_source(db, first.source.id)
    kept = node_named(db, "dread")
    # Still an end of the second source's relationship, so it stays for now.
    assert kept is not None and kept.state == "retracted"

    atlas_store.retract_source(db, second.source.id)
    assert node_named(db, "dread") is None
    assert row_counts(db) == baseline
