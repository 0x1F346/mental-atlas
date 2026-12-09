"""The words of a search never travel in an address (review 2026-12, F-21)."""

from fastapi.testclient import TestClient

from atlas.api.app import app

API = "/api/v1"


def test_search_takes_its_words_in_the_body_and_not_in_the_address(signed_in: TestClient) -> None:
    assert signed_in.get(f"{API}/search", params={"q": "dana"}).status_code == 405
    found = signed_in.post(f"{API}/search", json={"q": "dana"})
    assert found.status_code == 200 and found.json() == []


def test_no_route_reads_free_text_from_the_address() -> None:
    """An address is printed by the server's access log, so it carries ids, numbers,
    dates and fixed codes only (rule 9)."""
    # A review item's key is made of its kind, a relationship type and ids (review/items.py).
    made_of_ids = {"item_key"}
    free: list[str] = []
    for path, methods in app.openapi()["paths"].items():
        for method, operation in methods.items():
            for parameter in operation.get("parameters", []):
                schema = parameter.get("schema", {})
                options = schema.get("anyOf", [schema])
                plain = any(
                    option.get("type") == "string"
                    and not ({"format", "enum", "pattern", "const"} & option.keys())
                    for option in options
                )
                named = parameter["name"] not in made_of_ids
                if parameter["in"] in ("query", "path") and plain and named:
                    free.append(f"{method.upper()} {path} {parameter['name']}")
    assert free == []
