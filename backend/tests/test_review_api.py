"""The review routes (M6R-T6). Invented fixtures only."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import ItemEdit, Run
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import SourceKind
from atlas.evaluation.fixtures import ingest, load_fixture
from atlas.providers.base import Providers
from atlas.review.fingerprints import node_fingerprint
from atlas.review.modes import ReviewMode, set_review_modes
from tests.conftest import run_pipeline
from tests.test_extraction import use_oracle

API = "/api/v1"


def upload(
    client: TestClient, providers: Providers, user_id: uuid.UUID, name: str = "session_one"
) -> str:
    use_oracle(providers)
    with user_session(user_id) as session:
        set_review_modes(session, user_id, dict.fromkeys(SourceKind, ReviewMode.ALWAYS))
        source_id = ingest(session, user_id, load_fixture(name))
    run_pipeline(providers)
    return str(source_id)


def concept(doc: dict[str, Any], name: str) -> dict[str, Any]:
    found: dict[str, Any] = next(c for c in doc["concepts"] + doc["unsorted"] if c["name"] == name)
    return found


def decide(client: TestClient, source_id: str, key: str, **body: Any) -> Any:
    return client.put(f"{API}/sources/{source_id}/review/items/{key}", json=body)


def test_the_queue_and_the_window(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    queue = signed_in.get(f"{API}/review").json()
    assert [q["source_id"] for q in queue] == [source_id]
    assert queue[0]["decided"] == 0 and queue[0]["total"] > 10

    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    assert doc["source"]["status"] == "needs_review" and not doc["can_commit"]
    # Statements are there to look at, and are not among what there is to decide on (D-188).
    assert doc["statements"]
    assert doc["total"] == len(doc["concepts"]) + len(doc["unsorted"]) + len(doc["relationships"])
    assert all(c["type"] != "unsorted" for c in doc["concepts"])
    for c in doc["concepts"]:
        assert c["quotes"] and c["status_line"]
        assert c["is_hypothesis"] == (c["status"] == "hypothesis")
    dread = concept(doc, "dread")
    assert dread["is_new"] and dread["joins"] is None and dread["needed_by"]
    for r in doc["relationships"]:
        assert r["quotes"] and r["from_end"]["name"] and r["to_end"]["name"]
    quoted = {q["statement_key"] for c in doc["concepts"] for q in c["quotes"]}
    for s in doc["statements"]:
        if s["key"] in quoted:
            assert s["evidence_for"]
    # The owner's own Person node is only an end of relationships: nothing to decide on it.
    assert "Me" not in {c["name"] for c in doc["concepts"]}


def test_rejecting_a_concept_rejects_the_relationships_that_need_it(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    dread = concept(doc, "dread")
    after = decide(
        signed_in, source_id, dread["key"], verdict="rejected", reason="over_reach"
    ).json()
    rels = {r["key"]: r for r in after["relationships"]}
    for key in dread["needed_by"]:
        assert rels[key]["decision"]["verdict"] == "rejected"
    assert concept(after, "dread")["decision"]["reason"] == "over_reach"


def test_edits_are_checked_against_the_vocabulary_and_the_rules(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    statement = doc["statements"][0]

    refused = decide(
        signed_in, source_id, statement["key"], verdict="edited", edited={"quote": "x"}
    )
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "quote_not_editable"
    edited = decide(
        signed_in,
        source_id,
        statement["key"],
        verdict="edited",
        edited={"text": "Restated.", "kind": "reflection"},
    ).json()
    shown = next(s for s in edited["statements"] if s["key"] == statement["key"])
    assert (shown["text"], shown["kind"], shown["quote"]) == (
        "Restated.",
        "reflection",
        statement["quote"],
    )

    dread = concept(doc, "dread")
    bad_kind = decide(
        signed_in, source_id, dread["key"], verdict="edited", edited={"kind": "strength"}
    )
    assert bad_kind.json()["error"]["code"] == "kind_not_allowed"
    # Dread is the start of relationships only a feeling can start; becoming a Need breaks them.
    retype = decide(signed_in, source_id, dread["key"], verdict="edited", edited={"type": "need"})
    error = retype.json()["error"]
    assert retype.status_code == 422 and error["code"] == "relationships_would_go" and error["keys"]
    confirmed = decide(
        signed_in, source_id, dread["key"], verdict="edited", edited={"type": "need"}, confirm=True
    ).json()
    rels = {r["key"]: r for r in confirmed["relationships"]}
    assert all(rels[k]["decision"]["verdict"] == "rejected" for k in error["keys"])
    assert concept(confirmed, "dread")["type"] == "need"

    implied = next(c for c in doc["concepts"] if all(q["basis"] == "implied" for q in c["quotes"]))
    diagnosis = decide(
        signed_in,
        source_id,
        implied["key"],
        verdict="edited",
        edited={"type": "trait", "kind": "diagnosis"},
        confirm=True,
    )
    assert diagnosis.json()["error"]["code"] == "diagnosis_without_explicit_statement"


def test_a_match_can_be_split_off_but_not_edited(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    first = upload(signed_in, providers, account[0])
    signed_in.post(f"{API}/sources/{first}/review/bulk", json={"group": "all"})
    signed_in.post(f"{API}/sources/{first}/review/commit")
    run_pipeline(providers)
    second = upload(signed_in, providers, account[0], "session_two")
    doc = signed_in.get(f"{API}/sources/{second}/review").json()
    joined = next(c for c in doc["concepts"] if not c["is_new"])
    assert joined["joins"]["name"]

    refused = decide(signed_in, second, joined["key"], verdict="edited", edited={"name": "Other"})
    assert (
        refused.status_code == 409
        and refused.json()["error"]["code"] == "joined_concept_not_editable"
    )
    split = decide(signed_in, second, joined["key"], verdict="approved", as_new=True).json()
    assert concept(split, joined["name"])["decision"]["as_new"] is True


def test_commit_needs_every_decision_then_queues_the_commit(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    shame = concept(doc, "shame")
    dread = concept(doc, "dread")
    decide(signed_in, source_id, dread["key"], verdict="rejected")
    decide(signed_in, source_id, shame["key"], verdict="edited", edited={"name": "old shame"})

    doc_decided = signed_in.get(f"{API}/sources/{source_id}/review").json()["decided"]
    early = signed_in.post(f"{API}/sources/{source_id}/review/commit")
    assert early.status_code == 409 and early.json()["error"]["code"] == "review_incomplete"
    # A page of the window: only what was on it, and a change is never among the rest.
    page = [c["key"] for c in doc["concepts"] if c["name"] not in ("shame", "dread")][:2]
    by_page = signed_in.post(
        f"{API}/sources/{source_id}/review/bulk", json={"group": "all", "keys": page}
    ).json()
    decided = {c["key"] for c in by_page["concepts"] if c["decision"]}
    assert decided == {*page, dread["key"], shame["key"]}
    assert by_page["decided"] == doc_decided + 2
    by_type = signed_in.post(
        f"{API}/sources/{source_id}/review/bulk", json={"group": "concepts", "node_type": "person"}
    ).json()
    assert all(c["decision"] for c in by_type["concepts"] if c["type"] == "person")
    assert not all(s["decision"] for s in by_type["statements"])
    complete = signed_in.post(f"{API}/sources/{source_id}/review/bulk", json={}).json()
    assert complete["can_commit"] and complete["decided"] == complete["total"]
    assert concept(complete, "dread")["decision"]["verdict"] == "rejected"

    committed = signed_in.post(f"{API}/sources/{source_id}/review/commit")
    assert committed.status_code == 200 and committed.json()["status"] == "extracting"
    run_pipeline(providers)
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "ready"
    names = {m["name"] for m in signed_in.get(f"{API}/map").json()["landmarks"]}
    assert "old shame" in names and "shame" not in names and "dread" not in names
    assert signed_in.get(f"{API}/review").json() == []
    gone = signed_in.get(f"{API}/sources/{source_id}/review")
    assert gone.status_code == 409 and gone.json()["error"]["code"] == "not_in_review"


def test_the_window_warns_about_a_concept_deleted_before(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    with user_session(account[0]) as session:
        session.add(
            ItemEdit(
                user_id=account[0],
                target_kind="node",
                target_id=uuid.uuid4(),
                fingerprint=node_fingerprint("feeling", "dread"),
                action="delete",
            )
        )
    source_id = upload(signed_in, providers, account[0])
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    assert concept(doc, "dread")["removed_on"] is not None
    assert concept(doc, "shame")["removed_on"] is None


def test_a_source_with_nothing_left_to_decide_goes_on_by_itself(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    with user_session(account[0]) as session:
        for run in session.scalars(select(Run).where(Run.source_id == uuid.UUID(source_id))):
            output = dict(run.raw_output or {})
            if "statements" in output:
                output["statements"] = []
            if "proposal" in output:
                output["proposal"] = {**output["proposal"], "nodes": [], "edges": []}
            run.raw_output = output
    assert signed_in.get(f"{API}/review").json() == []
    run_pipeline(providers)
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "ready"
