"""Region light on the map (M12-T7, plan v2 sections 3 and 9.5). Invented data only."""

import uuid
from typing import Any

from fastapi.testclient import TestClient

from atlas.graph.light import FULL_LIGHT, region_light
from atlas.providers.base import Providers
from tests.test_item_edits import API, committed, done, landmark


def lights(client: TestClient) -> dict[str, float]:
    return {r["key"]: r["light"] for r in client.get(f"{API}/map").json()["regions"]}


def quotes_by_region(document: dict[str, Any]) -> dict[str, int]:
    found: dict[str, int] = {}
    for mark in document["landmarks"]:
        if mark["is_hypothesis"]:
            continue
        for area in {mark["life_area"], *(echo["area"] for echo in mark["echoes"])}:
            found[area] = found.get(area, 0) + mark["evidence_count"]
    return found


def test_light_rises_with_quotes_from_dark_to_full_and_the_first_quote_shows() -> None:
    assert region_light(0) == 0.0 and region_light(-1) == 0.0
    steps = [region_light(n) for n in range(FULL_LIGHT + 1)]
    assert steps == sorted(steps) and steps[1] >= 0.2
    assert region_light(FULL_LIGHT) == 1.0 == region_light(FULL_LIGHT * 10)


def test_a_map_with_nothing_on_it_is_dark_everywhere(signed_in: TestClient) -> None:
    assert set(lights(signed_in).values()) == {0.0}


def test_each_region_is_lit_by_the_quotes_behind_what_is_drawn_there(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    document = signed_in.get(f"{API}/map").json()
    quotes = quotes_by_region(document)
    assert quotes.get("work", 0) > 0
    # A guess is not something known: the fixture's hypothesis adds nothing.
    assert any(m["is_hypothesis"] and m["evidence_count"] for m in document["landmarks"])
    for region in document["regions"]:
        assert region["light"] == region_light(quotes.get(region["key"], 0))
    # Where nothing is drawn, nothing is lit.
    assert all(
        (region["light"] == 0.0) == (quotes.get(region["key"], 0) == 0)
        for region in document["regions"]
    )


def test_looking_at_the_map_changes_no_light(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    first = lights(signed_in)
    for _ in range(3):
        assert lights(signed_in) == first
    # Nothing about a region says when or how often: only its shape, name and light.
    region = signed_in.get(f"{API}/map").json()["regions"][0]
    assert set(region) == {"key", "name", "anchor", "polygon", "light"}


def test_a_deleted_concept_takes_its_light_with_it_and_a_restore_brings_it_back(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    committed(providers, account[0])
    dread = landmark(signed_in, "dread")
    assert not dread["is_hypothesis"] and dread["evidence_count"] > 0
    before = lights(signed_in)
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{dread['id']}"))
    after = lights(signed_in)
    assert after[dread["life_area"]] < before[dread["life_area"]]
    done(signed_in, providers, signed_in.post(f"{API}/nodes/{dread['id']}/restore"))
    assert lights(signed_in) == before
