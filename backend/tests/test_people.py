"""What people are called on the atlas (D-166). Every name here is invented."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import Node, NodeAlias
from atlas.db.session import user_session
from atlas.domain import people
from atlas.pipeline.concepts import PROMPT_VERSION, Pending, Working, fold, validate_concept
from atlas.pipeline.prompts import load_prompt
from atlas.pipeline.statements import StatementDraft
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_item_edits import done
from tests.test_test_data import landmarks, upload

API = "/api/v1"


@pytest.mark.parametrize(
    ("name", "others", "shown"),
    [
        ("My girlfriend", ["her", "Ines", "my girlfriend"], "Ines"),
        ("my mum", ["Mum", "Ruth"], "Ruth"),
        ("My girlfriend", ["her", "she", "the owner's girlfriend"], "My girlfriend"),
        ("Dana", ["Dee"], "Dana"),
        ("Mum", [], "Mum"),
    ],
)
def test_a_person_goes_by_their_own_name_when_it_is_known(
    name: str, others: list[str], shown: str
) -> None:
    assert people.own_name(name, others) == shown


def test_who_someone_is_is_a_note_in_the_owners_own_word() -> None:
    line = people.who_line
    assert line("Sam", "My Girlfriend", "current romantic partner") == "Sam\u2019s girlfriend"
    assert line("Sam", "Ines", "Current partner") == "Sam\u2019s partner"
    assert line("Sam", "Ruth", "mother", ["her", "my mum"]) == "Sam\u2019s mum"
    assert line(None, "Dana", "the owner's manager") == "Your manager"
    assert line("Sam", "Dana", None) is None


def test_what_was_only_so_for_a_few_days_is_not_kept() -> None:
    assert people.lasting("A partner, visiting him until Sunday.") == ""
    kept = "Calls every evening. Works as a nurse on weekends."
    assert people.lasting(f"{kept} Is in town this week.") == kept


def test_the_owner_is_called_by_name() -> None:
    assert people.with_owner("The owner's friend, who taught the owner to swim.", "Sam") == (
        "Sam\u2019s friend, who taught Sam to swim."
    )
    assert people.with_owner("The owner of this atlas.", "Sam") == "The owner of this atlas."


def _person(name: str, **more: object) -> dict[str, object]:
    link = {"statement": "S1", "stance": "supports", "basis": "explicit"}
    return {"type": "person", "name": name, "evidence": [link], **more}


def _window() -> dict[str, StatementDraft]:
    said = StatementDraft(
        "s1", "g1", 0, "self", "Ines came", 0, 9, "My girlfriend Ines came.", "report"
    )
    return {"S1": said}


def test_a_pronoun_is_nobodys_name() -> None:
    window = _window()
    by_id = {s.id: s for s in window.values()}
    checked = validate_concept(
        _person(
            "my girlfriend",
            also_called=["her", "she", "Ines"],
            description="Visiting until Sunday.",
        ),
        window,
        by_id,
    )
    assert isinstance(checked, Pending)
    assert (checked.name, checked.names) == ("Ines", ["Ines", "my girlfriend"])
    assert checked.description == ""
    # A person who is only "her" is nobody the atlas can name.
    work = Working(statements=window, existing={})
    assert [f["error"] for f in fold(work, {"concepts": [_person("her")]}, window, {}, False)] == [
        "pronoun_is_no_name"
    ]
    assert not work.pending
    # With the person it stands for, the words count for them and the name stays theirs.
    first = {**_person("Ines"), "ref": "a"}
    fold(work, {"concepts": [first]}, window, {}, False)
    fold(work, {"concepts": [{**_person("her"), "existing_id": "P1"}]}, window, {}, False)
    assert [p.names for p in work.pending.values()] == [["Ines"]]


def test_the_prompt_says_the_same() -> None:
    text = load_prompt("concepts", PROMPT_VERSION)
    assert "A pronoun" in text and "still be true in a year" in text


def test_the_atlas_shows_names_and_who_they_are(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    girlfriend = {"name": "My girlfriend", "relationship_to_owner": "current partner"}
    upload(signed_in, {"person": [girlfriend]})
    run_pipeline(providers)
    user_id = account[0]
    with user_session(user_id) as session:
        node = session.scalars(select(Node).where(Node.name == "My girlfriend")).one()
        node.description = "The owner's current partner, visiting him until Sunday."
        node_id = str(node.id)
        for name in ("her", "Ines", "she"):
            session.add(
                NodeAlias(
                    user_id=user_id, node_id=node.id, alias=name, normalized_alias=name.lower()
                )
            )
        me = session.scalars(select(Node).where(Node.is_system.is_(True))).first()
        assert me is not None
        me_id = str(me.id)
    assert signed_in.get(f"{API}/auth/me").json()["name"] is None
    done(
        signed_in,
        providers,
        signed_in.patch(f"{API}/nodes/{me_id}", json={"changes": {"name": "Sam"}}),
    )
    assert signed_in.get(f"{API}/auth/me").json()["name"] == "Sam"
    marks = landmarks(signed_in)
    assert "Sam" in marks and "Me" not in marks
    assert marks["Ines"]["about"] == "Sam\u2019s girlfriend"
    card = signed_in.get(f"{API}/nodes/{node_id}").json()
    assert (card["name"], card["who"], card["description"]) == (
        "Ines",
        "Sam\u2019s girlfriend",
        None,
    )
    assert card["aliases"] == ["My girlfriend"]
    assert signed_in.get(f"{API}/nodes/{me_id}").json()["aliases"] == []
    assert signed_in.post(f"{API}/search", json={"q": "she"}).json() == []

    # Changing the other names leaves the name they go by.
    change: dict[str, dict[str, object]] = {"changes": {"aliases": ["Inny"]}}
    done(signed_in, providers, signed_in.patch(f"{API}/nodes/{node_id}", json=change))
    card = signed_in.get(f"{API}/nodes/{node_id}").json()
    assert card["name"] == "Ines" and "Inny" in card["aliases"]
    # A name the owner gives always stands.
    change = {"changes": {"name": "my girlfriend, always"}}
    done(signed_in, providers, signed_in.patch(f"{API}/nodes/{node_id}", json=change))
    assert signed_in.get(f"{API}/nodes/{node_id}").json()["name"] == "my girlfriend, always"


def test_a_name_that_says_who_they_are_needs_no_note() -> None:
    assert people.who_line("Sam", "Mum", "mum") is None
    assert people.who_line("Sam", "Joan", "mum") == "Sam\u2019s mum"
