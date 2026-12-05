"""Decisions survive a reprocess by fingerprint (M6R-T5). Invented fixtures only."""

import uuid

from sqlalchemy import select

from atlas.db.models import Node, ReviewDecision, Source
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import SourceKind
from atlas.pipeline import sources
from atlas.pipeline.review import unmatched_decisions
from atlas.pipeline.stages import Stage
from atlas.providers.base import Providers
from atlas.review.fingerprints import edge_fingerprint, node_fingerprint, statement_fingerprint
from atlas.review.items import ItemKind, Verdict
from atlas.review.modes import ReviewMode, set_review_modes
from tests.conftest import make_user, run_pipeline
from tests.test_review_pipeline import by_name, commit, decide, proposal, start, status


def reprocess(user_id: uuid.UUID, providers: Providers, source_id: uuid.UUID, stage: Stage) -> None:
    with user_session(user_id) as session:
        source = session.get(Source, source_id)
        assert source is not None
        sources.reprocess(session, source, stage)
    run_pipeline(providers)


def test_fingerprints_name_what_an_item_is_about() -> None:
    source = uuid.uuid4()
    assert statement_fingerprint(source, 10, 20) == statement_fingerprint(str(source), 10, 20)
    assert statement_fingerprint(source, 10, 20) != statement_fingerprint(source, 10, 21)
    assert node_fingerprint("feeling", "Dread ") == node_fingerprint("feeling", "dread")
    assert node_fingerprint("feeling", "dread") != node_fingerprint("sensation", "dread")
    a, b = node_fingerprint("feeling", "dread"), node_fingerprint("person", "dana")
    assert edge_fingerprint("ABOUT", a, b) != edge_fingerprint("ABOUT", b, a)
    assert "dread" not in node_fingerprint("feeling", "dread")  # A hash, not the content.


def test_decisions_are_prefilled_after_a_reprocess(providers: Providers) -> None:
    user_id = make_user(review=True)
    source_id = start(user_id, providers)
    with user_session(user_id) as session:
        run, drafts, held = proposal(session, source_id)
        shame = by_name(held["nodes"], "shame")
        decide(session, source_id, run, ItemKind.NODE, shame["node_id"], Verdict.REJECTED)
        decide(
            session,
            source_id,
            run,
            ItemKind.STATEMENT,
            drafts[1]["id"],
            Verdict.EDITED,
            {"text": "Restated by the owner."},
        )

    for stage in (Stage.CONCEPTS, Stage.STATEMENTS):
        reprocess(user_id, providers, source_id, stage)
        assert status(user_id, source_id) == "needs_review"
        with user_session(user_id) as session:
            new_run, new_drafts, new_held = proposal(session, source_id)
            assert new_run.id != run.id
            new_shame = by_name(new_held["nodes"], "shame")
            carried = {
                (d.item_kind, d.item_key): d
                for d in session.scalars(
                    select(ReviewDecision).where(ReviewDecision.run_id == new_run.id)
                )
            }
            assert carried[("node", new_shame["node_id"])].verdict == "rejected"
            edited = carried[("statement", new_drafts[1]["id"])]
            assert edited.edited_payload == {"text": "Restated by the owner."}
            assert edited.carried_from is not None and len(carried) == 2
            source = session.get(Source, source_id)
            assert source is not None
            assert unmatched_decisions(session, source, new_run) == []

    commit(user_id, providers, source_id)
    with user_session(user_id) as session:
        assert "shame" not in set(session.scalars(select(Node.normalized_name)))


def test_a_decision_that_no_longer_matches_is_kept_and_listed(providers: Providers) -> None:
    user_id = make_user(review=True)
    source_id = start(user_id, providers)
    with user_session(user_id) as session:
        run, _, held = proposal(session, source_id)
        decide(
            session, source_id, run, ItemKind.NODE, held["nodes"][0]["node_id"], Verdict.REJECTED
        )
        stale = session.scalars(select(ReviewDecision)).one()
        stale.fingerprint = node_fingerprint("feeling", "a concept the model no longer proposes")
        stale_id = stale.id

    reprocess(user_id, providers, source_id, Stage.CONCEPTS)
    with user_session(user_id) as session:
        new_run, _, _ = proposal(session, source_id)
        source = session.get(Source, source_id)
        assert source is not None
        assert [d.id for d in unmatched_decisions(session, source, new_run)] == [stale_id]
        assert not session.scalars(
            select(ReviewDecision).where(ReviewDecision.run_id == new_run.id)
        ).all()
        assert session.get(ReviewDecision, stale_id) is not None


def test_with_review_off_carried_decisions_are_applied_at_commit(providers: Providers) -> None:
    user_id = make_user(review=True)
    source_id = start(user_id, providers)
    with user_session(user_id) as session:
        run, _, held = proposal(session, source_id)
        shame = by_name(held["nodes"], "shame")
        decide(session, source_id, run, ItemKind.NODE, shame["node_id"], Verdict.REJECTED)
    commit(user_id, providers, source_id)

    with user_session(user_id) as session:
        set_review_modes(session, user_id, dict.fromkeys(SourceKind, ReviewMode.OFF))
    reprocess(user_id, providers, source_id, Stage.CONCEPTS)

    assert status(user_id, source_id) == "ready"
    with user_session(user_id) as session:
        names = set(session.scalars(select(Node.normalized_name)))
        assert "shame" not in names and "dread" in names
