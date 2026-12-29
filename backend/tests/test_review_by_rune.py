"""Reviewing by rune (D-188): what was folded into one can be taken out again, words can be
left out of it, and approving it approves the rest. Invented data only."""

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import Edge, NodeAlias, Statement
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import SourceKind
from atlas.providers.base import Providers
from atlas.review.modes import ReviewMode, set_review_modes
from tests.conftest import run_pipeline
from tests.test_grouping import CONCEPTS, SAID, heard, line, rune, said_for, stored
from tests.test_review_api import API, concept, decide

REHEARSING = "rehearsing first"
CALLS = "behaviour|rehearsing calls"
MESSAGES = "behaviour|rewriting messages"
GROUPED = [rune(["rewriting messages", "rehearsing calls"], "behaviour", REHEARSING)]
FEAR_LEADS = line("LED_TO", "c", "a", "T3")


@pytest.fixture
def db(account: tuple[uuid.UUID, str]) -> Iterator[Session]:
    """The atlas of whoever is signed in."""
    with user_session(account[0]) as session:
        yield session


@pytest.fixture
def waiting(signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]) -> str:
    """A source in review with two behaviours folded into one rune."""
    with user_session(account[0]) as session:
        set_review_modes(session, account[0], dict.fromkeys(SourceKind, ReviewMode.ALWAYS))
    source_id, _ = heard(providers, account[0], GROUPED, CONCEPTS, [FEAR_LEADS])
    return str(source_id)


def window(client: TestClient, source_id: str) -> dict[str, Any]:
    doc: dict[str, Any] = client.get(f"{API}/sources/{source_id}/review").json()
    return doc


def key_of(doc: dict[str, Any], quote: str) -> str:
    return next(str(s["key"]) for s in doc["statements"] if s["quote"] == quote)


def finish(client: TestClient, providers: Providers, source_id: str) -> None:
    client.post(f"{API}/sources/{source_id}/review/bulk", json={"group": "concepts"})
    done = client.post(f"{API}/sources/{source_id}/review/commit")
    assert done.status_code == 200, done.json()
    run_pipeline(providers)


def test_the_owner_says_in_the_review_whether_it_was_a_turning_point(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str], db: Session
) -> None:
    with user_session(account[0]) as session:
        set_review_modes(session, account[0], dict.fromkeys(SourceKind, ReviewMode.ALWAYS))
    keys = {**CONCEPTS[5], "type": "event", "attributes": {"life_turned": "suggested"}}
    source_id = str(heard(providers, account[0], [], [keys])[0])
    shown = concept(window(signed_in, source_id), "handing in the shop keys")
    assert shown["attributes"] == {"life_turned": "suggested"}
    answer = {"attributes": {**shown["attributes"], "turning_point": "turning_point"}}
    assert (
        decide(signed_in, source_id, shown["key"], verdict="edited", edited=answer).status_code
        == 200
    )
    finish(signed_in, providers, source_id)
    assert stored(db)["handing in the shop keys"].attributes == {
        "life_turned": "suggested",
        "turning_point": "turning_point",
    }


def test_the_window_says_what_was_folded_in(signed_in: TestClient, waiting: str) -> None:
    doc = window(signed_in, waiting)
    shown = concept(doc, REHEARSING)
    assert [(f["key"], f["name"], f["made_own"]) for f in shown["folded"]] == [
        (MESSAGES, "rewriting messages", False),
        (CALLS, "rehearsing calls", False),
    ]
    assert shown["folded"][1]["statement_keys"] == [key_of(doc, SAID[1])]
    assert concept(doc, "fear of going blank")["folded"] == []


def test_approving_a_rune_approves_its_words_and_no_others(
    signed_in: TestClient, waiting: str
) -> None:
    before = window(signed_in, waiting)
    first = key_of(before, SAID[0])
    decide(signed_in, waiting, first, verdict="edited", edited={"text": "They rewrite."})
    doc = decide(signed_in, waiting, concept(before, REHEARSING)["key"], verdict="approved").json()
    verdicts = {s["quote"]: (s["decision"] or {}).get("verdict") for s in doc["statements"]}
    # The answer the owner had already given stands.
    assert (verdicts[SAID[0]], verdicts[SAID[1]], verdicts[SAID[2]]) == ("edited", "approved", None)


def test_a_review_is_finished_with_the_runes_decided(
    signed_in: TestClient, providers: Providers, waiting: str, db: Session
) -> None:
    assert not window(signed_in, waiting)["can_commit"]
    doc = signed_in.post(f"{API}/sources/{waiting}/review/bulk", json={"group": "concepts"}).json()
    assert doc["can_commit"] and doc["decided"] < doc["total"]
    assert doc["relationships"] and not any(r["decision"] for r in doc["relationships"])
    finish(signed_in, providers, waiting)
    nodes = stored(db)
    lines = db.execute(select(Edge.from_node_id, Edge.to_node_id)).all()
    assert [tuple(one) for one in lines] == [
        (nodes["fear of going blank"].id, nodes[REHEARSING].id)
    ]


def test_what_was_folded_in_can_be_a_rune_of_its_own(
    signed_in: TestClient, providers: Providers, waiting: str, db: Session
) -> None:
    key = concept(window(signed_in, waiting), REHEARSING)["key"]
    doc = decide(signed_in, waiting, key, verdict="edited", edited={"made_own": [CALLS]}).json()
    shown = concept(doc, REHEARSING)
    assert [f["made_own"] for f in shown["folded"]] == [False, True]
    finish(signed_in, providers, waiting)
    nodes = stored(db)
    assert said_for(db, nodes[REHEARSING]) == {SAID[0]}
    assert said_for(db, nodes["rehearsing calls"]) == {SAID[1]}
    assert nodes["rehearsing calls"].type == "behaviour"
    # The next source must not find the first by a name that is now the other's.
    names = select(NodeAlias.alias).where(NodeAlias.node_id == nodes[REHEARSING].id)
    assert "rehearsing calls" not in set(db.scalars(names))


def test_words_left_out_of_a_rune_are_kept_and_support_it_no_longer(
    signed_in: TestClient, providers: Providers, waiting: str, db: Session
) -> None:
    doc = window(signed_in, waiting)
    key, words = concept(doc, REHEARSING)["key"], key_of(doc, SAID[1])
    left_out = {"left_out": [words.partition(":")[2]]}
    doc = decide(signed_in, waiting, key, verdict="edited", edited=left_out).json()
    assert [q["left_out"] for q in concept(doc, REHEARSING)["quotes"]] == [False, True]
    # Approving it, or changing something else on it, does not bring them back.
    decide(signed_in, waiting, key, verdict="approved")
    decide(signed_in, waiting, key, verdict="edited", edited={"name": "rehearsing"})
    doc = decide(signed_in, waiting, key, verdict="approved").json()
    one = next(c for c in doc["concepts"] if c["key"] == key)
    assert [q["left_out"] for q in one["quotes"]] == [False, True]
    finish(signed_in, providers, waiting)
    kept = stored(db)
    rehearsing = next(
        n for n in kept.values() if n.type == "behaviour" and SAID[0] in said_for(db, n)
    )
    assert said_for(db, rehearsing) == {SAID[0]}
    assert SAID[1] in set(db.scalars(select(Statement.quote)))


def test_what_was_taken_out_can_be_put_back(signed_in: TestClient, waiting: str) -> None:
    key = concept(window(signed_in, waiting), REHEARSING)["key"]
    decide(signed_in, waiting, key, verdict="edited", edited={"made_own": [CALLS]})
    doc = decide(signed_in, waiting, key, verdict="edited", edited={"made_own": []}).json()
    shown = concept(doc, REHEARSING)
    assert not any(f["made_own"] for f in shown["folded"])
    assert shown["decision"]["verdict"] == "approved"


@pytest.mark.parametrize(
    ("edited", "code"),
    [
        ({"made_own": [CALLS, MESSAGES]}, "nothing_left"),
        ({"made_own": ["belief|something else"]}, "not_in_this_rune"),
        ({"left_out": [str(uuid.uuid4())]}, "not_in_this_rune"),
        ({"left_out": "x"}, "not_in_this_rune"),
    ],
)
def test_a_rune_keeps_some_words_and_only_what_is_in_it_can_be_taken_out(
    signed_in: TestClient, waiting: str, edited: dict[str, Any], code: str
) -> None:
    key = concept(window(signed_in, waiting), REHEARSING)["key"]
    refused = decide(signed_in, waiting, key, verdict="edited", edited=edited)
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, code)


def test_what_was_made_its_own_outlives_the_rune_it_was_taken_from(
    signed_in: TestClient, providers: Providers, waiting: str, db: Session
) -> None:
    """Rejecting the rune afterwards is not taking back what was taken out of it."""
    key = concept(window(signed_in, waiting), REHEARSING)["key"]
    decide(signed_in, waiting, key, verdict="edited", edited={"made_own": [CALLS]})
    assert decide(signed_in, waiting, key, verdict="rejected", reason="other").status_code == 200
    finish(signed_in, providers, waiting)
    nodes = stored(db)
    assert REHEARSING not in nodes
    assert said_for(db, nodes["rehearsing calls"]) == {SAID[1]}


def test_a_rune_made_its_own_comes_back_as_it_was_read() -> None:
    """Joining can change how a statement stands behind the whole. A guess stays a guess."""
    from atlas.review.items import _made_own

    guess = {"statement_id": "s1", "stance": "supports", "basis": "implied"}
    node = {
        "type": "feeling", "name": "dread",
        "evidence": [{**guess, "basis": "explicit"}, {**guess, "statement_id": "s2"}],
        "folded": [
            {"type": "feeling", "name": "dread", "statement_ids": ["s2"]},
            {"type": "feeling", "name": "unease", "statement_ids": ["s1"], "links": [guess]},
        ],
    }  # fmt: skip
    made = _made_own(node, {"made_own": ["feeling|unease"]})
    assert [(m["name"], m["evidence"]) for m in made] == [("unease", [guess])]
