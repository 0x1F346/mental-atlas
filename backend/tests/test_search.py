"""M6F-T11: finding concepts on the map by name, other name or description."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import Node, NodeAlias
from atlas.db.session import user_session
from atlas.domain.text import normalize_name
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeEmbedder, FakeExtractionModel
from tests.conftest import run_pipeline
from tests.test_sources_api import API, create_text


def prepared(client: TestClient, account: tuple[uuid.UUID, str], providers: Providers) -> Node:
    """A processed invented entry, with one concept given another name and a description."""
    create_text(client)
    run_pipeline(providers)
    with user_session(account[0]) as session:
        node = session.scalars(
            select(Node).where(Node.is_system.is_(False), Node.state == "active").order_by(Node.id)
        ).first()
        assert node is not None
        node.description = "An invented note about lighthouses."
        session.add(
            NodeAlias(
                user_id=account[0],
                node_id=node.id,
                alias="Zebra crossing",
                normalized_alias=normalize_name("Zebra crossing"),
            )
        )
        session.flush()
        session.expunge(node)
        return node


def search(client: TestClient, q: str) -> list[dict[str, object]]:
    response = client.get(f"{API}/search", params={"q": q})
    assert response.status_code == 200, response.json()
    return list(response.json())


def test_a_concept_is_found_by_name_other_name_and_description(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    node = prepared(signed_in, account, providers)
    by_name = search(signed_in, node.name.upper())
    assert by_name[0]["id"] == str(node.id) and by_name[0]["matched"] == "name"
    by_alias = search(signed_in, "zebra")
    assert [(hit["id"], hit["matched"], hit["alias"]) for hit in by_alias] == [
        (str(node.id), "alias", "Zebra crossing")
    ]
    by_description = search(signed_in, "lighthouses invented")
    assert [(hit["id"], hit["matched"]) for hit in by_description] == [
        (str(node.id), "description")
    ]


def test_every_word_must_match_and_an_empty_search_finds_nothing(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    prepared(signed_in, account, providers)
    assert search(signed_in, "zebra giraffe") == []
    assert search(signed_in, "   ") == []


def test_a_deleted_concept_is_not_found(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    node = prepared(signed_in, account, providers)
    assert signed_in.delete(f"{API}/nodes/{node.id}").status_code == 202
    run_pipeline(providers)
    assert search(signed_in, "zebra") == []


def test_searching_calls_no_provider(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    prepared(signed_in, account, providers)
    assert isinstance(providers.extraction, FakeExtractionModel)
    assert isinstance(providers.embedder, FakeEmbedder)
    before = len(providers.extraction.calls)
    embedded: list[int] = []
    original = providers.embedder.embed

    def counting(texts: list[str]) -> list[list[float]]:
        embedded.append(len(texts))
        return original(texts)

    providers.embedder.embed = counting  # type: ignore[method-assign]
    search(signed_in, "zebra")
    assert len(providers.extraction.calls) == before and embedded == []
