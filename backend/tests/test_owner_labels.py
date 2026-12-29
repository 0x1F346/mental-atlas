"""Vocabulary version 3: labels only the owner sets (D-075, D-079)."""

import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from atlas.domain.generated.vocabulary import NODE_ATTRIBUTE_MODELS, OWNER_ONLY_FIELDS, NodeType
from atlas.domain.labels import over_as
from atlas.pipeline.concepts import (
    PROMPT_VERSION,
    Pending,
    person_description,
    validate_concept,
)
from atlas.pipeline.prompts import load_prompt
from atlas.pipeline.statements import StatementDraft
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_item_edits import done
from tests.test_review_api import decide
from tests.test_review_api import upload as review_upload
from tests.test_test_data import landmarks, upload

API = "/api/v1"
GENERATED = Path(__file__).parents[1] / "atlas" / "domain" / "generated"


# What a person can work through, so what can be marked resolved (D-144).
RESOLVABLE = (
    NodeType.SITUATION,
    NodeType.FEELING,
    NodeType.SENSATION,
    NodeType.BELIEF,
    NodeType.BEHAVIOUR,
    NodeType.NEED,
)


def test_the_owner_only_fields_are_the_approved_ones() -> None:
    assert {
        NodeType.PERSON: frozenset({"vital_status", "time_status"}),
        NodeType.GROUP: frozenset({"time_status"}),
        NodeType.GOAL: frozenset({"category"}),
        # Whether an occasion was a turning point is the owner's to say (D-192).
        NodeType.EVENT: frozenset({"turning_point"}),
        NodeType.ROLE: frozenset({"time_status"}),
        **dict.fromkeys(RESOLVABLE, frozenset({"time_status"})),
    } == OWNER_ONLY_FIELDS


def test_a_struggle_can_be_resolved_and_a_person_cannot() -> None:
    for node_type in RESOLVABLE:
        fields = NODE_ATTRIBUTE_MODELS[node_type](time_status="resolved")
        assert fields.model_dump(mode="json")["time_status"] == "resolved"
    for node_type in (NodeType.PERSON, NodeType.GROUP, NodeType.ROLE):
        with pytest.raises(ValidationError):
            NODE_ATTRIBUTE_MODELS[node_type](time_status="resolved")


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
    found = signed_in.post(f"{API}/search", json={"q": "dana"}).json()
    assert found[0]["labels"] == labels


def test_a_person_description_that_only_restates_the_relationship_is_emptied() -> None:
    assert person_description("The owner's father.", "father") == ""
    assert person_description("Their Father", "father") == ""
    kept = "Criticises the owner's work in front of others."
    assert person_description(kept, "manager") == kept
    assert person_description("The owner's father.", None) == "The owner's father."
    assert "relationship_to_owner" in load_prompt("concepts", PROMPT_VERSION)


def test_who_this_is_answered_in_review_reaches_the_atlas(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = review_upload(signed_in, providers, account[0])
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    person = next(c for c in doc["concepts"] if c["type"] == "person" and c["is_new"])
    answer = {
        "name": "Invented Name",
        "aliases": [*person["aliases"], person["name"]],
        "attributes": {
            **person["attributes"],
            "relationship_to_owner": "manager",
            "vital_status": "living",
            "time_status": "past",
        },
    }
    saved = decide(signed_in, source_id, person["key"], verdict="edited", edited=answer)
    assert saved.status_code == 200, saved.json()
    signed_in.post(f"{API}/sources/{source_id}/review/bulk", json={})
    assert signed_in.post(f"{API}/sources/{source_id}/review/commit").status_code == 200
    run_pipeline(providers)

    mark = landmarks(signed_in)["Invented Name"]
    assert mark["labels"] == {"time_status": "past", "vital_status": "living"}
    detail = signed_in.get(f"{API}/nodes/{mark['id']}").json()
    assert detail["attributes"]["relationship_to_owner"] == "manager"
    # The name it was found under stays, so a later source still matches it.
    assert person["name"] in detail["aliases"]


def test_what_is_over_is_what_the_owner_marked_or_a_goal_that_is_done() -> None:
    assert over_as({"time_status": "resolved"}) == "resolved"
    assert over_as({"time_status": "past", "relationship_to_owner": "father"}) == "past"
    assert over_as({"progress": "reached"}) == "reached"
    for still in ({}, {"time_status": "current"}, {"progress": "open"}, {"occurrence": "happened"}):
        assert over_as(still) is None
