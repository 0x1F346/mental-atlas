"""Regression tests for defects found in the review of M6R. Invented fixtures only."""

import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.live import all_rows
from atlas.db.models import Edge, Evidence, ItemEdit, Node, Run, Statement
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import (
    ENDPOINTS,
    KIND_REQUIRED,
    NodeType,
    RelationshipType,
    SourceKind,
)
from atlas.domain.rules import RuleViolation
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeExtractionModel, FakeTranscriber
from atlas.review import edits
from atlas.review.modes import ReviewMode, set_review_modes
from atlas.review.validate import EDITABLE_NODE_TYPES
from tests.conftest import run_pipeline
from tests.test_ingestion import UNCLEAR_SCRIPT, status_of, upload_audio
from tests.test_item_edits import API, committed, done, landmark, names
from tests.test_review_api import concept, decide, upload


def reprocess(client: TestClient, providers: Providers, source_id: object, stage: str) -> None:
    response = client.post(f"{API}/sources/{source_id}/reprocess", json={"stage": stage})
    assert response.status_code == 200
    run_pipeline(providers)
    assert client.get(f"{API}/sources/{source_id}").json()["status"] == "ready"


def test_a_second_edit_in_the_review_window_keeps_the_first(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    dread = concept(doc, "dread")
    decide(signed_in, source_id, dread["key"], verdict="edited", edited={"name": "Sunday dread"})
    after = decide(
        signed_in, source_id, dread["key"], verdict="edited", edited={"description": "Weekly."}
    ).json()
    shown = concept(after, "Sunday dread")
    assert shown["description"] == "Weekly."
    assert shown["decision"]["edited"] == {"name": "Sunday dread", "description": "Weekly."}

    # The same for a statement, whose period is checked across the two edits.
    statement = doc["statements"][0]
    decide(
        signed_in, source_id, statement["key"], verdict="edited", edited={"about_to": "2024-03-01"}
    )
    late = decide(
        signed_in,
        source_id,
        statement["key"],
        verdict="edited",
        edited={"about_from": "2025-01-01"},
    )
    assert late.status_code == 422 and late.json()["error"]["code"] == "invalid_dates"
    kept = decide(
        signed_in, source_id, statement["key"], verdict="edited", edited={"text": "Restated."}
    ).json()
    shown_statement = next(s for s in kept["statements"] if s["key"] == statement["key"])
    assert (shown_statement["text"], shown_statement["about_to"]) == ("Restated.", "2024-03-01")


def test_a_type_change_in_review_sees_the_ends_the_owner_gave_a_relationship(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    new = {c["key"] for c in doc["concepts"] if c["is_new"]}
    ends = {
        end["node_id"]: end
        for r in doc["relationships"]
        for end in (r["from_end"], r["to_end"])
        if end["key"] in new
    }
    # A relationship, and another new concept of the type its `to` end has.
    rel, other = next(
        (r, end)
        for r in doc["relationships"]
        for end in ends.values()
        if end["type"] == r["to_end"]["type"]
        and end["node_id"] not in (r["from_end"]["node_id"], r["to_end"]["node_id"])
    )
    moved = decide(
        signed_in, source_id, rel["key"], verdict="edited", edited={"to_node_id": other["node_id"]}
    )
    assert moved.status_code == 200, moved.json()
    allowed = ENDPOINTS[RelationshipType(rel["type"])][1]
    wrong = next(
        t for t in sorted(EDITABLE_NODE_TYPES - allowed - KIND_REQUIRED - {NodeType.UNSORTED})
    )
    retype = decide(
        signed_in, source_id, other["key"], verdict="edited", edited={"type": wrong.value}
    )
    error = retype.json()["error"]
    assert error["code"] == "relationships_would_go" and rel["key"] in error["keys"]


def test_a_statements_period_is_checked_against_the_stored_end(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    dread = landmark(signed_in, "dread")
    item = signed_in.get(f"{API}/nodes/{dread['id']}/evidence").json()["items"][0]
    url = f"{API}/statements/{item['statement_id']}"
    done(signed_in, providers, signed_in.patch(url, json={"changes": {"about_to": "2024-03-01"}}))
    late = signed_in.patch(url, json={"changes": {"about_from": "2025-01-01"}})
    assert late.status_code == 422 and late.json()["error"]["code"] == "invalid_dates"


def _joined(session: Session) -> tuple[Edge, Node, Node]:
    """A relationship between two concepts the owner can delete."""
    for edge in session.scalars(select(Edge).order_by(Edge.id)):
        a, b = session.get(Node, edge.from_node_id), session.get(Node, edge.to_node_id)
        assert a is not None and b is not None
        if not a.is_system and not b.is_system:
            return edge, a, b
    raise AssertionError("no relationship between two deletable concepts")


def test_restoring_a_concept_leaves_a_relationship_to_a_deleted_concept_deleted(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    with user_session(account[0]) as session:
        edge, a, b = _joined(session)
        edge_id, a_id, b_id = edge.id, a.id, b.id
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{a_id}"))
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{b_id}"))
    done(signed_in, providers, signed_in.post(f"{API}/nodes/{a_id}/restore"))

    with user_session(account[0]) as session:
        assert session.get(Edge, edge_id) is None  # Still deleted: its other end is.
        live = set(session.scalars(select(Node.id)))
        for other in session.scalars(select(Edge)):
            assert {other.from_node_id, other.to_node_id} <= live
        for link in session.scalars(select(Evidence).where(Evidence.target_kind == "edge")):
            assert session.get(Edge, link.target_id) is not None
    # It is listed on its own now, and comes back once both ends are in the atlas.
    listed = {i["id"] for i in signed_in.get(f"{API}/deleted").json()}
    assert str(edge_id) in listed
    blocked = signed_in.post(f"{API}/edges/{edge_id}/restore")
    assert blocked.json()["error"]["code"] == "endpoint_deleted"
    done(signed_in, providers, signed_in.post(f"{API}/nodes/{b_id}/restore"))
    done(signed_in, providers, signed_in.post(f"{API}/edges/{edge_id}/restore"))
    with user_session(account[0]) as session:
        restored = session.get(Edge, edge_id)
        assert restored is not None and restored.evidence_count >= 1


def test_a_relationship_goes_and_returns_with_the_event_it_happened_in(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    with user_session(account[0]) as session:
        edge, _, _ = _joined(session)
        ends = {edge.from_node_id, edge.to_node_id}
        event = next(
            n
            for n in session.scalars(select(Node).where(Node.type == "event").order_by(Node.id))
            if n.id not in ends
        )
        edge_id, event_id = edge.id, event.id
    done(
        signed_in,
        providers,
        signed_in.patch(
            f"{API}/edges/{edge_id}", json={"changes": {"context_event_id": str(event_id)}}
        ),
    )

    # Making the Event something else would leave the relationship happening in a non-Event.
    retype = signed_in.patch(f"{API}/nodes/{event_id}", json={"changes": {"type": "need"}})
    error = retype.json()["error"]
    assert error["code"] == "relationships_would_go" and str(edge_id) in error["keys"]

    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{event_id}"))
    with user_session(account[0]) as session:
        assert session.get(Edge, edge_id) is None
    done(signed_in, providers, signed_in.post(f"{API}/nodes/{event_id}/restore"))
    with user_session(account[0]) as session:
        back = session.get(Edge, edge_id)
        assert back is not None and back.context_event_id == event_id

    # Deleted again, a purge goes through and leaves no relationship pointing at nothing.
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{event_id}"))
    purge = signed_in.post(f"{API}/deleted/purge")
    run_pipeline(providers)
    assert signed_in.get(f"{API}/jobs/{purge.json()['job_id']}").json()["status"] == "succeeded"
    assert signed_in.get(f"{API}/deleted").json() == []


def test_a_deleted_statement_stays_out_of_a_reprocess_from_concepts(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = committed(providers, account[0])
    dread = landmark(signed_in, "dread")
    items = signed_in.get(f"{API}/nodes/{dread['id']}/evidence").json()["items"]
    gone, edited = uuid.UUID(items[0]["statement_id"]), None
    with user_session(account[0]) as session:
        quote = session.scalars(all_rows(select(Statement.quote).where(Statement.id == gone))).one()
        edited = next(
            s.id for s in session.scalars(select(Statement).order_by(Statement.id)) if s.id != gone
        )
    done(signed_in, providers, signed_in.delete(f"{API}/statements/{gone}"))
    done(
        signed_in,
        providers,
        signed_in.patch(
            f"{API}/statements/{edited}", json={"changes": {"text": "Restated by me."}}
        ),
    )

    model = providers.extraction
    assert isinstance(model, FakeExtractionModel)
    model.calls.clear()
    reprocess(signed_in, providers, source_id, "concepts")

    seen: list[dict[str, Any]] = [
        s for call in model.calls for s in (call.context or {}).get("statements", [])
    ]
    assert seen and quote not in {s["quote"] for s in seen}  # Never in a model context.
    assert "Restated by me." in {s["text"] for s in seen}
    with user_session(account[0]) as session:
        stored = session.scalars(all_rows(select(Statement).where(Statement.id == gone))).one()
        assert stored.deleted_at is not None
        links = session.scalars(select(Evidence).where(Evidence.statement_id == gone)).all()
        assert links == []


def test_a_replayed_edit_that_now_breaks_a_rule_is_skipped_not_fatal(
    signed_in: TestClient,
    providers: Providers,
    account: tuple[uuid.UUID, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_id = committed(providers, account[0])
    dread, shame = landmark(signed_in, "dread"), landmark(signed_in, "shame")
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{dread['id']}"))
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{shame['id']}"))

    real, calls = edits.finish, []

    def first_breaks_a_rule(*args: Any, **kwargs: Any) -> None:
        calls.append(1)
        if len(calls) == 1:
            raise RuleViolation("diagnosis_without_explicit_statement")
        real(*args, **kwargs)

    monkeypatch.setattr(edits, "finish", first_breaks_a_rule)
    reprocess(signed_in, providers, source_id, "statements")

    # The first replay was undone alone; the second was applied; the source committed.
    shown = names(signed_in)
    assert len({"dread", "shame"} & shown) == 1
    with user_session(account[0]) as session:
        replayed = [e for e in session.scalars(select(ItemEdit)) if "_reapplied" in (e.after or {})]
        assert len(replayed) == 1


def test_the_speaker_run_keeps_its_usage_when_it_waits_for_the_owner(
    db: Session, user_id: uuid.UUID, providers: Providers, audio_bytes: bytes, tmp_path: Path
) -> None:
    transcriber = providers.transcriber
    assert isinstance(transcriber, FakeTranscriber)
    transcriber.script = UNCLEAR_SCRIPT
    source_id = upload_audio(user_id, providers, audio_bytes, tmp_path)
    run_pipeline(providers)
    assert status_of(db, source_id) == "needs_speaker_check"
    run = db.scalars(select(Run).where(Run.source_id == source_id, Run.kind == "speakers")).one()
    assert run.model and run.prompt_version


def test_test_data_keeps_earlier_rejections_once_review_is_off(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    def modes(mode: ReviewMode) -> None:
        with user_session(account[0]) as session:
            set_review_modes(session, account[0], dict.fromkeys(SourceKind, mode))

    modes(ReviewMode.ALWAYS)
    created = signed_in.post(
        f"{API}/sources",
        json={
            "kind": "test_data",
            "title": "Invented test data",
            "occurred_at": "2026-03-02T18:00:00Z",
            "test_data": {"feeling": ["dread"], "person": [{"name": "Dana"}]},
        },
    )
    source_id = created.json()["source"]["id"]
    run_pipeline(providers)
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    decide(signed_in, source_id, concept(doc, "Dana")["key"], verdict="rejected", reason="other")
    signed_in.post(f"{API}/sources/{source_id}/review/bulk", json={})
    signed_in.post(f"{API}/sources/{source_id}/review/commit")
    run_pipeline(providers)
    assert "Dana" not in names(signed_in) and "dread" in names(signed_in)

    modes(ReviewMode.OFF)
    reprocess(signed_in, providers, source_id, "statements")
    assert "Dana" not in names(signed_in) and "dread" in names(signed_in)
