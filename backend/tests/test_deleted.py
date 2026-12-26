"""The deleted list, restore from it, purge, and settings (M6R-T8). Invented fixtures only."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.db.live import all_rows
from atlas.db.models import Edge, Evidence, ItemEdit, Node, Statement
from atlas.db.session import user_session
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_item_edits import API, committed, done, landmark, names


def test_the_deleted_list_groups_each_delete_and_restores_from_it(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    dread, shame = landmark(signed_in, "dread"), landmark(signed_in, "shame")
    relationships = len(signed_in.get(f"{API}/nodes/{dread['id']}").json()["relationships"])
    quote = signed_in.get(f"{API}/nodes/{shame['id']}/evidence").json()["items"][0]
    assert signed_in.get(f"{API}/deleted").json() == []

    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{dread['id']}?reason=over_reach"))
    done(signed_in, providers, signed_in.delete(f"{API}/evidence/{quote['id']}"))

    listed = signed_in.get(f"{API}/deleted").json()
    assert [(i["kind"], i["id"]) for i in listed] == [
        ("evidence", quote["id"]),
        ("nodes", dread["id"]),
    ]
    node_item = listed[1]
    assert (node_item["title"], node_item["type"], node_item["reason"]) == (
        "dread",
        "feeling",
        "over_reach",
    )
    # Its relationships, their quotes and its own quotes went with it.
    assert node_item["also_deleted"] >= relationships + dread["evidence_count"]
    assert listed[0]["title"].endswith("as a quote for shame")
    assert listed[0]["source_title"]

    done(signed_in, providers, signed_in.post(f"{API}/nodes/{dread['id']}/restore"))
    assert [i["kind"] for i in signed_in.get(f"{API}/deleted").json()] == ["evidence"]
    assert "dread" in names(signed_in)


def test_relationships_a_type_change_removed_come_back_with_their_quotes(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    dread = landmark(signed_in, "dread")
    retype = signed_in.patch(f"{API}/nodes/{dread['id']}", json={"changes": {"type": "need"}})
    error = retype.json()["error"]
    assert error["code"] == "relationships_would_go" and error["keys"]
    done(
        signed_in,
        providers,
        signed_in.patch(
            f"{API}/nodes/{dread['id']}", json={"changes": {"type": "need"}, "confirm": True}
        ),
    )
    listed = {i["id"]: i for i in signed_in.get(f"{API}/deleted").json()}
    edge_id = error["keys"][0]
    assert listed[edge_id]["kind"] == "edges" and listed[edge_id]["reason"] == "wrong_type"
    assert listed[edge_id]["also_deleted"] >= 1

    # Back to a feeling, then the relationship is restored with its quotes.
    done(
        signed_in,
        providers,
        signed_in.patch(f"{API}/nodes/{dread['id']}", json={"changes": {"type": "feeling"}}),
    )
    done(signed_in, providers, signed_in.post(f"{API}/edges/{edge_id}/restore"))
    with user_session(account[0]) as session:
        edge = session.get(Edge, uuid.UUID(edge_id))
        assert edge is not None and edge.state == "active" and edge.evidence_count >= 1


def test_purge_removes_deleted_rows_for_good_and_keeps_the_log(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    dread = landmark(signed_in, "dread")
    statement_id = signed_in.get(f"{API}/nodes/{dread['id']}/evidence").json()["items"][0][
        "statement_id"
    ]
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{dread['id']}"))
    done(signed_in, providers, signed_in.delete(f"{API}/statements/{statement_id}"))
    before = set(names(signed_in))

    purge = signed_in.post(f"{API}/deleted/purge")
    assert purge.status_code == 202 and purge.json()["items"] == 2
    run_pipeline(providers)
    job = signed_in.get(f"{API}/jobs/{purge.json()['job_id']}").json()
    assert job["status"] == "succeeded"

    assert signed_in.get(f"{API}/deleted").json() == []
    assert set(names(signed_in)) == before
    with user_session(account[0]) as session:
        for model in (Statement, Node, Edge, Evidence):
            left = session.scalar(
                all_rows(
                    select(func.count()).select_from(model).where(model.deleted_at.is_not(None))
                )
            )
            assert left == 0, model.__tablename__
        assert session.scalar(select(func.count()).select_from(ItemEdit)) == 2


def test_review_mode_per_source_kind(signed_in: TestClient) -> None:
    # The test account was made with review off (conftest); a new kind setting replaces it.
    modes = signed_in.get(f"{API}/settings").json()["review_modes"]
    assert set(modes) == {
        "therapy_session",
        "voice_note",
        "journal",
        "archive",
        "chat",
        "check_in",
        "note",
        "answer",
        "test_data",
    }
    changed = signed_in.put(f"{API}/settings", json={"review_modes": {"journal": "always"}})
    assert changed.json()["review_modes"]["journal"] == "always"
    assert signed_in.get(f"{API}/settings").json()["review_modes"]["journal"] == "always"
    bad = signed_in.put(f"{API}/settings", json={"review_modes": {"journal": "sometimes"}})
    assert bad.status_code == 422
