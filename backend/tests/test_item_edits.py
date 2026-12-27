"""The owner's edits after commit (M6R-T7). Invented fixtures only."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.live import all_rows
from atlas.db.models import Edge, Evidence, ItemEdit, Node
from atlas.db.session import user_session
from atlas.evaluation.fixtures import ingest, load_fixture
from atlas.graph.store import load_graph
from atlas.pipeline.concepts import load_existing
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_extraction import use_oracle

API = "/api/v1"


def committed(providers: Providers, user_id: uuid.UUID, name: str = "session_one") -> uuid.UUID:
    use_oracle(providers)
    with user_session(user_id) as session:
        source_id = ingest(session, user_id, load_fixture(name))
    run_pipeline(providers)
    return source_id


def landmark(client: TestClient, name: str) -> dict[str, Any]:
    found: dict[str, Any] = next(
        m for m in client.get(f"{API}/map").json()["landmarks"] if m["name"] == name
    )
    return found


def names(client: TestClient) -> set[str]:
    return {m["name"] for m in client.get(f"{API}/map").json()["landmarks"]}


def done(client: TestClient, providers: Providers, response: Any) -> dict[str, Any]:
    """Run the queued item job and return its final state."""
    assert response.status_code == 202, response.json()
    job_id = response.json()["id"]
    run_pipeline(providers)
    job: dict[str, Any] = client.get(f"{API}/jobs/{job_id}").json()
    assert job["status"] == "succeeded", job
    return job


def test_an_edit_is_applied_by_the_worker_and_logged(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    dread = landmark(signed_in, "dread")

    queued = signed_in.patch(
        f"{API}/nodes/{dread['id']}",
        json={"changes": {"name": "a sense of dread", "life_area": "family"}},
    )
    # Nothing changes until the worker runs the job.
    assert "dread" in names(signed_in)
    done(signed_in, providers, queued)

    detail = signed_in.get(f"{API}/nodes/{dread['id']}").json()
    assert detail["name"] == "a sense of dread" and "dread" in detail["aliases"]
    assert detail["life_area"] == "family"
    history = signed_in.get(f"{API}/nodes/{dread['id']}/history").json()
    assert [h["action"] for h in history] == ["edit"]
    assert history[0]["before"]["name"] == "dread"
    assert history[0]["after"]["name"] == "a sense of dread"
    with user_session(account[0]) as session:
        node = session.get(Node, uuid.UUID(dread["id"]))
        assert node is not None and set(node.owner_set) == {"name", "life_area"}


def test_a_deleted_item_stays_stored_but_is_gone_everywhere_until_restored(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    dread = landmark(signed_in, "dread")
    node_id = uuid.UUID(dread["id"])

    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{node_id}?reason=over_reach"))

    assert "dread" not in names(signed_in)
    assert signed_in.get(f"{API}/nodes/{node_id}").status_code == 404
    with user_session(account[0]) as session:
        assert session.scalar(select(Node.id).where(Node.id == node_id)) is None
        stored = session.scalars(all_rows(select(Node).where(Node.id == node_id))).one()
        assert stored.deleted_at is not None and stored.deleted_reason == "over_reach"
        edges = session.scalars(all_rows(select(Edge).where(Edge.from_node_id == node_id))).all()
        assert edges and all(e.deleted_at == stored.deleted_at for e in edges)
        assert node_id not in {n.id for n in load_graph(session).nodes()}
        assert str(node_id) not in load_existing(session)

    # Deleting a deleted item is refused; restoring brings back the item and its cascade.
    again = signed_in.delete(f"{API}/nodes/{node_id}")
    assert again.status_code == 422 and again.json()["error"]["code"] == "item_deleted"
    done(signed_in, providers, signed_in.post(f"{API}/nodes/{node_id}/restore"))
    assert landmark(signed_in, "dread")["evidence_count"] == dread["evidence_count"]
    with user_session(account[0]) as session:
        live = session.scalars(select(Edge).where(Edge.from_node_id == node_id)).all()
        assert len(live) == len(edges)
    history = signed_in.get(f"{API}/nodes/{node_id}/history").json()
    assert [h["action"] for h in history] == ["restore", "delete"]


def test_refusals_come_back_at_once_and_queue_nothing(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    me = landmark(signed_in, "Me")
    shame = landmark(signed_in, "shame")

    system = signed_in.delete(f"{API}/nodes/{me['id']}")
    assert system.status_code == 422 and system.json()["error"]["code"] == "system_node"
    diagnosis = signed_in.patch(
        f"{API}/nodes/{shame['id']}",
        json={"changes": {"type": "trait", "kind": "diagnosis"}, "confirm": True},
    )
    assert diagnosis.json()["error"]["code"] == "diagnosis_without_explicit_statement"
    missing = signed_in.delete(f"{API}/edges/{uuid.uuid4()}")
    assert missing.status_code == 404
    with user_session(account[0]) as session:
        assert session.scalars(select(ItemEdit)).first() is None

    # A relationship cannot come back while a concept at one end is deleted.
    dread = landmark(signed_in, "dread")
    edge_id = signed_in.get(f"{API}/nodes/{dread['id']}").json()["relationships"][0]["edge_id"]
    done(signed_in, providers, signed_in.delete(f"{API}/edges/{edge_id}"))
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{dread['id']}"))
    blocked = signed_in.post(f"{API}/edges/{edge_id}/restore")
    assert blocked.json()["error"]["code"] == "endpoint_deleted"


def test_merge_folds_one_concept_into_another_of_the_same_type(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    dread, shame = landmark(signed_in, "dread"), landmark(signed_in, "shame")
    dana = landmark(signed_in, "Dana")
    refused = signed_in.post(f"{API}/nodes/{dread['id']}/merge", json={"into": dana["id"]})
    assert refused.json()["error"]["code"] == "types_differ"

    done(
        signed_in,
        providers,
        signed_in.post(f"{API}/nodes/{shame['id']}/merge", json={"into": dread["id"]}),
    )
    assert "shame" not in names(signed_in)
    merged = signed_in.get(f"{API}/nodes/{dread['id']}").json()
    assert "shame" in merged["aliases"]
    assert merged["evidence_count"] == dread["evidence_count"] + shame["evidence_count"]


def test_split_moves_some_quotes_to_a_new_concept(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    target = next(
        m
        for m in signed_in.get(f"{API}/map").json()["landmarks"]
        if m["evidence_count"] >= 2 and not m["is_self"] and m["type"] != "person"
    )
    items = signed_in.get(f"{API}/nodes/{target['id']}/evidence").json()["items"]
    everything = signed_in.post(
        f"{API}/nodes/{target['id']}/split",
        json={"statement_ids": [i["statement_id"] for i in items], "changes": {"name": "x"}},
    )
    assert everything.json()["error"]["code"] == "split_needs_both"

    done(
        signed_in,
        providers,
        signed_in.post(
            f"{API}/nodes/{target['id']}/split",
            json={"statement_ids": [items[0]["statement_id"]], "changes": {"name": "the split"}},
        ),
    )
    split = landmark(signed_in, "the split")
    assert split["evidence_count"] == 1 and split["type"] == target["type"]
    assert landmark(signed_in, target["name"])["evidence_count"] == target["evidence_count"] - 1


def test_edits_and_deletes_survive_a_reprocess(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = committed(providers, account[0])
    dread, shame = landmark(signed_in, "dread"), landmark(signed_in, "shame")
    done(
        signed_in,
        providers,
        signed_in.patch(f"{API}/nodes/{dread['id']}", json={"changes": {"name": "old dread"}}),
    )
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{shame['id']}"))

    reprocessed = signed_in.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "concepts"})
    assert reprocessed.status_code == 200
    run_pipeline(providers)
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "ready"

    shown = names(signed_in)
    assert "old dread" in shown and "dread" not in shown and "shame" not in shown
    renamed = landmark(signed_in, "old dread")
    assert renamed["id"] != dread["id"]  # A new row, with the owner's edit applied again.
    history = signed_in.get(f"{API}/nodes/{renamed['id']}/history").json()
    assert history[0]["reapplied"] is True
    with user_session(account[0]) as session:
        gone = session.scalars(
            all_rows(select(Node).where(Node.name == "shame", Node.deleted_at.is_not(None)))
        ).all()
        assert gone
        links = session.scalars(
            all_rows(select(Evidence).where(Evidence.target_id == gone[-1].id))
        ).all()
        assert links and all(link.deleted_at is not None for link in links)
