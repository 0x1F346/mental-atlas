"""Quality counts, and reprocessing and retraction with deleted and edited rows (M6R-T9).

Invented fixtures only.
"""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.db.live import all_rows
from atlas.db.models import Edge, Evidence, ItemEdit, Node, ReviewDecision, Run, Statement
from atlas.db.session import user_session
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_item_edits import API, committed, done, landmark, names
from tests.test_review_api import concept, decide, upload

ATLAS = (Statement, Node, Edge, Evidence)


def counts(user_id: uuid.UUID) -> dict[str, tuple[int, int]]:
    """(all rows, live rows) per atlas table."""
    with user_session(user_id) as session:
        return {
            model.__tablename__: (
                session.scalar(all_rows(select(func.count()).select_from(model))) or 0,
                session.scalar(select(func.count()).select_from(model)) or 0,
            )
            for model in ATLAS
        }


def test_quality_counts_verdicts_reasons_types_sources_and_weeks(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    dread, shame = concept(doc, "dread"), concept(doc, "shame")
    decide(signed_in, source_id, dread["key"], verdict="rejected", reason="over_reach")
    decide(signed_in, source_id, shame["key"], verdict="edited", edited={"name": "old shame"})
    signed_in.post(f"{API}/sources/{source_id}/review/bulk", json={})
    signed_in.post(f"{API}/sources/{source_id}/review/commit")
    run_pipeline(providers)
    old_shame = landmark(signed_in, "old shame")
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{old_shame['id']}?reason=duplicate"))

    report: dict[str, Any] = signed_in.get(f"{API}/review/quality").json()
    total = report["total"]
    with user_session(account[0]) as session:
        decided = session.scalar(select(func.count()).select_from(ReviewDecision))
    assert total["approved"] + total["edited"] + total["rejected"] == decided
    assert (total["edited"], total["deleted_after"]) == (1, 1)
    assert total["rejected"] >= 1 + len(dread["needed_by"])
    feelings = next(g for g in report["by_concept_type"] if g["key"] == "feeling")
    assert (feelings["rejected"], feelings["edited"], feelings["deleted_after"]) == (1, 1, 1)
    assert [s["source_id"] for s in report["by_source"]] == [source_id]
    assert report["by_source"][0]["deleted_after"] == 1
    concepts = doc["concepts"]
    [outcome] = report["outcomes"]
    assert outcome["source_id"] == source_id
    assert outcome["found"] == len(concepts)
    assert outcome["joined"] == sum(not c["is_new"] for c in concepts)
    assert outcome["rejected"] >= 1
    assert outcome["found"] == outcome["joined"] + outcome["new"] + outcome["rejected"]
    assert sum(w["approved"] for w in report["by_week"]) == total["approved"]
    reasons = {r["reason"]: r["count"] for r in report["by_reason"]}
    assert reasons["duplicate"] == 1 and reasons["over_reach"] >= 1
    # Counts only: no names or text anywhere in the report.
    flat = str(report)
    assert "dread" not in flat and "shame" not in flat


def test_reprocessing_twice_with_edits_and_deletes_leaves_identical_rows(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = committed(providers, account[0])
    dread, shame = landmark(signed_in, "dread"), landmark(signed_in, "shame")
    statement = signed_in.get(f"{API}/nodes/{dread['id']}/evidence").json()["items"][0]
    done(
        signed_in,
        providers,
        signed_in.patch(f"{API}/nodes/{dread['id']}", json={"changes": {"name": "old dread"}}),
    )
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{shame['id']}"))
    done(
        signed_in,
        providers,
        signed_in.patch(
            f"{API}/statements/{statement['statement_id']}",
            json={"changes": {"text": "Restated by me."}},
        ),
    )

    def reprocess() -> dict[str, tuple[int, int]]:
        response = signed_in.post(
            f"{API}/sources/{source_id}/reprocess", json={"stage": "statements"}
        )
        assert response.status_code == 200
        run_pipeline(providers)
        assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "ready"
        return counts(account[0])

    first, second = reprocess(), reprocess()
    assert first == second
    shown = names(signed_in)
    assert "old dread" in shown and "dread" not in shown and "shame" not in shown
    with user_session(account[0]) as session:
        texts = session.scalars(
            select(Statement.text).where(Statement.source_id == source_id)
        ).all()
        assert "Restated by me." in texts
        # Each reprocess logs the replays; the owner's three changes are still the originals.
        originals = session.scalars(select(ItemEdit)).all()
        assert sum(1 for e in originals if "_reapplied" not in (e.after or {})) == 3


def test_deleting_a_source_removes_its_deleted_and_edited_rows_and_their_log(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    first = committed(providers, account[0])
    second = committed(providers, account[0], "session_two")
    only_first = [
        m
        for m in signed_in.get(f"{API}/map").json()["landmarks"]
        if m["source_ids"] == [str(first)]
    ]
    assert only_first
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{only_first[0]['id']}"))
    quote = signed_in.get(f"{API}/nodes/{landmark(signed_in, 'Dana')['id']}/evidence").json()[
        "items"
    ][0]
    done(
        signed_in,
        providers,
        signed_in.patch(f"{API}/evidence/{quote['id']}", json={"changes": {"basis": "implied"}}),
    )

    assert signed_in.delete(f"{API}/sources/{first}").status_code == 204
    run_pipeline(providers)
    with user_session(account[0]) as session:
        runs = select(Run.id).where(Run.source_id == first)
        for model in ATLAS:
            left = session.scalar(
                all_rows(select(func.count()).select_from(model).where(model.run_id.in_(runs)))
            )
            assert left == 0, model.__tablename__
        assert (
            session.scalar(
                select(func.count()).select_from(ItemEdit).where(ItemEdit.source_id == first)
            )
            == 0
        )
        statements = session.scalar(
            select(func.count()).select_from(Statement).where(Statement.source_id == second)
        )
        assert statements


def test_what_became_of_a_source_is_about_its_latest_reading(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    signed_in.post(f"{API}/sources/{source_id}/review/bulk", json={})
    signed_in.post(f"{API}/sources/{source_id}/review/commit")
    run_pipeline(providers)
    [before] = signed_in.get(f"{API}/review/quality").json()["outcomes"]

    def read_again() -> list[dict[str, Any]]:
        signed_in.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "concepts"})
        run_pipeline(providers)
        listed: list[dict[str, Any]] = signed_in.get(f"{API}/review/quality").json()["outcomes"]
        return listed

    # The same again: the decisions are carried over, and counted once.
    assert read_again() == [before]
    # Nothing found this time: what was decided on the first reading is not counted.
    nothing: dict[str, Any] = {"concepts": [], "relationships": [], "unsorted": []}
    providers.extraction.handlers["concepts"] = lambda _: nothing  # type: ignore[attr-defined]
    assert read_again() == []
