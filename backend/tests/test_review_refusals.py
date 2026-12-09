"""An owner's change the atlas cannot take is refused with a reason, not a database
error (review 2026-12, F-28). Invented fixtures only."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.ids import new_id
from atlas.db.live import all_rows
from atlas.db.models import Edge, Evidence, Node
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import NodeType
from atlas.providers.base import Providers
from tests.test_item_edits import API, committed, done, landmark


def an_edge(client: TestClient) -> str:
    dread = landmark(client, "dread")
    return str(client.get(f"{API}/nodes/{dread['id']}").json()["relationships"][0]["edge_id"])


def twin_of(user_id: uuid.UUID, edge_id: str, *, in_an_event: bool = False) -> uuid.UUID:
    """Record the same relationship again, as a later source would; with `in_an_event`,
    as it held on one occasion, which makes it a relationship of its own."""
    with user_session(user_id) as session:
        first = session.scalars(all_rows(select(Edge).where(Edge.id == uuid.UUID(edge_id)))).one()
        event = session.scalars(
            select(Node.id).where(
                Node.type == NodeType.EVENT.value,
                Node.id.not_in([first.from_node_id, first.to_node_id]),
            )
        ).first()
        twin = Edge(
            id=new_id(),
            user_id=user_id,
            type=first.type,
            from_node_id=first.from_node_id,
            to_node_id=first.to_node_id,
            context_event_id=event if in_an_event else first.context_event_id,
            status=first.status,
            run_id=first.run_id,
        )
        session.add(twin)
        session.flush()
        return twin.id


def test_a_relationship_recorded_again_since_its_delete_cannot_be_restored_beside_its_twin(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    edge_id = an_edge(signed_in)
    done(signed_in, providers, signed_in.delete(f"{API}/edges/{edge_id}"))
    twin_of(account[0], edge_id)

    refused = signed_in.post(f"{API}/edges/{edge_id}/restore")
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "relationship_exists"


def test_a_relationship_cannot_be_edited_into_one_the_atlas_already_holds(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    twin = twin_of(account[0], an_edge(signed_in), in_an_event=True)

    refused = signed_in.patch(f"{API}/edges/{twin}", json={"changes": {"context_event_id": None}})
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "relationship_exists"


def test_a_quote_cannot_be_tied_to_the_same_item_twice_with_the_same_stance(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    with user_session(account[0]) as session:
        link = session.scalars(select(Evidence).where(Evidence.stance == "supports")).first()
        assert link is not None
        against = Evidence(
            id=new_id(),
            user_id=account[0],
            statement_id=link.statement_id,
            target_kind=link.target_kind,
            target_id=link.target_id,
            stance="contradicts",
            basis=link.basis,
            run_id=link.run_id,
        )
        session.add(against)
        session.flush()
        against_id = against.id

    refused = signed_in.patch(
        f"{API}/evidence/{against_id}", json={"changes": {"stance": "supports"}}
    )
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "link_exists"
