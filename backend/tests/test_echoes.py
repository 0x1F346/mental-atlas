"""One concept in more than one life area (M6F-T7). Invented fixtures only."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import MapPosition
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import LifeArea
from atlas.graph.geometry import Geometry
from atlas.pipeline.place import layout_seed
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_item_edits import done
from tests.test_test_data import landmarks, upload

API = "/api/v1"


def also_in(client: TestClient, providers: Providers, node_id: str, areas: list[str]) -> None:
    done(
        client,
        providers,
        client.patch(f"{API}/nodes/{node_id}", json={"changes": {"also_in": areas}}),
    )


def test_the_owner_puts_a_concept_in_a_second_area_and_takes_it_out_again(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    upload(signed_in, {"person": [{"name": "Dana", "life_area": "family"}], "feeling": ["dread"]})
    run_pipeline(providers)
    dana = landmarks(signed_in)["Dana"]
    assert dana["echoes"] == [] and dana["life_area"] == "family"

    # The home area is left out: an echo is for another area.
    also_in(signed_in, providers, dana["id"], ["work", "family"])
    after = landmarks(signed_in)["Dana"]
    assert (after["x"], after["y"]) == (dana["x"], dana["y"])  # The concept itself did not move.
    assert [echo["area"] for echo in after["echoes"]] == ["work"]
    geometry = Geometry(layout_seed(account[0]))
    echo = after["echoes"][0]
    assert geometry.region_of((echo["x"], echo["y"])) is LifeArea.WORK
    detail = signed_in.get(f"{API}/nodes/{dana['id']}").json()
    assert detail["also_in"] == ["work"]
    history = signed_in.get(f"{API}/nodes/{dana['id']}/history").json()
    assert history[0]["before"]["also_in"] == [] and history[0]["after"]["also_in"] == ["work"]

    # Another edit leaves the echo where it is.
    done(
        signed_in,
        providers,
        signed_in.patch(f"{API}/nodes/{dana['id']}", json={"changes": {"description": "x"}}),
    )
    assert landmarks(signed_in)["Dana"]["echoes"] == after["echoes"]

    also_in(signed_in, providers, dana["id"], [])
    assert landmarks(signed_in)["Dana"]["echoes"] == []
    with user_session(account[0]) as session:
        assert session.scalars(select(MapPosition).where(MapPosition.area.is_not(None))).all() == []


def test_echoes_are_refused_where_they_make_no_sense(
    signed_in: TestClient, providers: Providers
) -> None:
    upload(signed_in, {"feeling": ["dread"]})
    run_pipeline(providers)
    marks = landmarks(signed_in)
    wrong = signed_in.patch(
        f"{API}/nodes/{marks['dread']['id']}", json={"changes": {"also_in": ["the moon"]}}
    )
    assert wrong.status_code == 422 and wrong.json()["error"]["code"] == "unknown_life_area"
    # The owner's own concept sits at the centre and has no echo.
    me = signed_in.patch(
        f"{API}/nodes/{marks['Me']['id']}", json={"changes": {"also_in": ["work"]}}
    )
    assert me.status_code == 422 and me.json()["error"]["code"] == "system_node"
