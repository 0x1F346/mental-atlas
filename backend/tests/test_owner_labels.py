"""Vocabulary version 3: labels only the owner sets (D-075, D-079)."""

import json
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from atlas.domain.generated.vocabulary import NODE_ATTRIBUTE_MODELS, OWNER_ONLY_FIELDS, NodeType
from atlas.pipeline.concepts import Pending, validate_concept
from atlas.pipeline.statements import StatementDraft
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_item_edits import done
from tests.test_test_data import landmarks, upload

API = "/api/v1"
GENERATED = Path(__file__).parents[1] / "atlas" / "domain" / "generated"


def test_the_owner_only_fields_are_the_approved_ones() -> None:
    assert {
        NodeType.PERSON: frozenset({"vital_status", "time_status"}),
        NodeType.GROUP: frozenset({"time_status"}),
        NodeType.SITUATION: frozenset({"time_status"}),
        NodeType.GOAL: frozenset({"category"}),
        NodeType.ROLE: frozenset({"time_status"}),
    } == OWNER_ONLY_FIELDS


def test_a_model_is_never_offered_an_owner_only_field() -> None:
    owned = {name for names in OWNER_ONLY_FIELDS.values() for name in names}
    schema = json.loads((GENERATED / "extraction_schema.json").read_text())
    concept = schema["record_concepts"]["input_schema"]["properties"]["concepts"]["items"]
    offered = set(concept["properties"]["attributes"]["properties"])
    assert offered and not offered & owned
    prompt = (GENERATED / "vocabulary_prompt.md").read_text()
    assert not any(name in prompt for name in owned)


def test_an_owner_only_field_returned_by_a_model_is_dropped() -> None:
    statement = StatementDraft(
        id="s1",
        segment_id="g1",
        segment_idx=0,
        speaker_role="self",
        quote="my father",
        quote_start=0,
        quote_end=9,
        text="The owner mentions their father.",
        kind="report",
    )
    checked = validate_concept(
        {
            "type": "person",
            "name": "my father",
            "description": "",
            "evidence": [{"statement": "T1", "stance": "supports", "basis": "explicit"}],
            "attributes": {
                "relationship_to_owner": "father",
                "vital_status": "deceased",
                "time_status": "past",
            },
        },
        {"T1": statement},
        {"s1": statement},
    )
    assert isinstance(checked, Pending)
    assert checked.attributes == {"relationship_to_owner": "father"}


def test_the_owner_sets_labels_and_a_wrong_value_is_refused(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    upload(
        signed_in,
        {
            "person": [{"name": "Dana", "relationship_to_owner": "manager", "life_area": "work"}],
            "goal": ["run a marathon"],
        },
    )
    run_pipeline(providers)
    marks = landmarks(signed_in)
    dana, goal = marks["Dana"]["id"], marks["run a marathon"]["id"]

    labels = {"relationship_to_owner": "manager", "vital_status": "living", "time_status": "past"}
    done(
        signed_in,
        providers,
        signed_in.patch(f"{API}/nodes/{dana}", json={"changes": {"attributes": labels}}),
    )
    done(
        signed_in,
        providers,
        signed_in.patch(
            f"{API}/nodes/{goal}", json={"changes": {"attributes": {"category": "health"}}}
        ),
    )
    assert signed_in.get(f"{API}/nodes/{dana}").json()["attributes"] == labels
    assert signed_in.get(f"{API}/nodes/{goal}").json()["attributes"] == {"category": "health"}
    history = signed_in.get(f"{API}/nodes/{dana}/history").json()
    assert history[0]["after"]["attributes"]["time_status"] == "past"

    wrong = signed_in.patch(
        f"{API}/nodes/{dana}", json={"changes": {"attributes": {"vital_status": "pregnant"}}}
    )
    assert wrong.status_code == 422
    # A goal has no time status: its place in time is its `progress`.
    assert "time_status" not in NODE_ATTRIBUTE_MODELS[NodeType.GOAL].model_fields


def test_labels_reach_the_map_and_an_event_shows_its_time_from_what_happened(
    signed_in: TestClient, providers: Providers
) -> None:
    upload(
        signed_in,
        {
            "person": ["Dana"],
            "event": [
                {"name": "the review meeting", "occurrence": "happened"},
                {"name": "the move", "occurrence": "planned"},
                "a walk",
            ],
            "feeling": ["dread"],
        },
    )
    run_pipeline(providers)
    marks = landmarks(signed_in)
    assert marks["Dana"]["labels"] == {}
    assert marks["the review meeting"]["labels"] == {"time_status": "past"}
    assert marks["the move"]["labels"] == {"time_status": "tentative"}
    assert marks["a walk"]["labels"] == {} and marks["dread"]["labels"] == {}

    edit = {"changes": {"attributes": {"time_status": "past", "vital_status": "deceased"}}}
    done(signed_in, providers, signed_in.patch(f"{API}/nodes/{marks['Dana']['id']}", json=edit))
    labels = {"time_status": "past", "vital_status": "deceased"}
    assert landmarks(signed_in)["Dana"]["labels"] == labels
    assert signed_in.get(f"{API}/nodes/{marks['Dana']['id']}").json()["labels"] == labels
    found = signed_in.get(f"{API}/search", params={"q": "dana"}).json()
    assert found[0]["labels"] == labels
